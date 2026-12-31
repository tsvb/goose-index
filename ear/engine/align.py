"""Pairwise: which seconds of one version are the same written music as another version.

A chain of local alignments: matched runs must follow the song's order, and between runs
either version may do whatever it likes for as long as it likes. That is the shape of the
problem. Two versions agree through the verses, part for jams of different lengths, and
may meet again for the ending.
"""
from __future__ import annotations
import numpy as np
from numba import njit
from .features import Features, STEP

CONTEXT = 8.0  # seconds of music compared at once; one chord matches everywhere, a phrase does not


def embed(f: Features) -> np.ndarray:
    """(n, dims) unit vectors; each row is CONTEXT seconds of centered chroma."""
    def norm(c):
        c = c - c.mean(1, keepdims=True)
        c = c / (np.linalg.norm(c, axis=1, keepdims=True) + 1e-6)
        return c - c.mean(0, keepdims=True)  # the drone every frame shares says nothing
    x = np.hstack([norm(f.treble), 0.8 * norm(f.bass)])
    half = int(CONTEXT / 2 / STEP)
    offs = np.arange(-half, half + 1, 2)
    n = len(x)
    rows = [x[np.clip(np.arange(n) + o, 0, n - 1)] * np.exp(-0.5 * (o / (half * 0.8)) ** 2) for o in offs]
    e = np.hstack(rows).astype(np.float32)
    return e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-6)


def shift(e: np.ndarray, k: int) -> np.ndarray:
    """Transpose an embedding by k semitones (some songs changed key over the years)."""
    return np.roll(e.reshape(len(e), -1, 12), k, axis=2).reshape(len(e), -1)


def similarity(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Cosine similarity, scored by how much it stands out from its own row and column.

    A vamp resembles every other vamp, so raw similarity calls two unrelated jams in one
    key a match. What marks written music is that it matches *there* and not elsewhere.
    """
    s = a @ b.T
    r = (s - s.mean(1, keepdims=True)) / (s.std(1, keepdims=True) + 0.05)
    c = (s - s.mean(0, keepdims=True)) / (s.std(0, keepdims=True) + 0.05)
    return np.minimum(r, c) * 0.5 + 2.0 * s


@njit(cache=True, fastmath=True)
def _chain(s, thr, open_cost, bend):
    n, m = s.shape
    D = np.zeros((n + 1, m + 1), np.float32)
    M = np.full((n + 1, m + 1), -1e9, np.float32)
    tm = np.zeros((n + 1, m + 1), np.int8)
    td = np.zeros((n + 1, m + 1), np.int8)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best = D[i - 1, j - 1] - open_cost; k = 0
            v = M[i - 1, j - 1]
            if v > best: best = v; k = 1
            if j > 1:
                v = M[i - 1, j - 2] - bend
                if v > best: best = v; k = 2
            if i > 1:
                v = M[i - 2, j - 1] - bend
                if v > best: best = v; k = 3
            x = s[i - 1, j - 1] - thr
            if x < -1.5: x = -1.5
            if x > 1.5: x = 1.5
            M[i, j] = best + x; tm[i, j] = k
            d = M[i, j]; q = 0
            if D[i - 1, j] >= d: d = D[i - 1, j]; q = 1
            if D[i, j - 1] > d: d = D[i, j - 1]; q = 2
            D[i, j] = d; td[i, j] = q
    path = np.full(n, -1, np.int32)
    i, j = n, m
    inside = False
    while i > 0 and j > 0:
        if not inside:
            if D[i, j] <= 0: break
            q = td[i, j]
            if q == 1: i -= 1
            elif q == 2: j -= 1
            else: inside = True
        else:
            path[i - 1] = j - 1
            k = tm[i, j]
            if k == 0: inside = False; i -= 1; j -= 1
            elif k == 1: i -= 1; j -= 1
            elif k == 2: i -= 1; j -= 2
            else:
                path[i - 2] = j - 1
                i -= 2; j -= 1
    return path, D[n, m]


THR, OPEN, BEND = 2.0, 8.0, 0.4
# What a whole path must add up to. On real audience tapes, 27 of 28 pairs of one song's
# versions scored 84 or more in the home key; 45 pairs of different songs stayed at or under 25 in
# five keys each (Arcadia and Madhuvan, 2026-12-31). Mean similarity does not separate them: rough
# tapes of the same song average 2.4, and so do scraps shared by strangers.
MIN_SCORE = 50.0


def match(a: np.ndarray, b: np.ndarray, transpose=(0,), enough=45.0) -> tuple[np.ndarray, float]:
    """For each frame of a, the frame of b playing the same written moment, or -1.

    Keys are tried in the order given, stopping at the first that shares `enough` seconds.
    """
    best = (np.full(len(a), -1, np.int32), 0.0)
    for k in transpose:
        s = similarity(a, shift(b, k) if k else b)
        path, score = _chain(s, THR, OPEN, BEND)
        if score < MIN_SCORE:
            continue
        if score > best[1]:
            best = (path, float(score))
        if (path >= 0).sum() * STEP >= enough:
            break
    return best


def likely_transpositions(a: Features, b: Features, tries=4) -> list[int]:
    """Unison first, then the other keys in order of how well overall note use lines up."""
    ca, cb = (np.log1p(x.treble.mean(0) + x.bass.mean(0)) for x in (a, b))
    ca, cb = ca - ca.mean(), cb - cb.mean()
    order = np.argsort([-float(ca @ np.roll(cb, k)) for k in range(12)])
    return [0] + [int(k) for k in order if k][:tries]


def melody_left_over(f: Features, reach=16.0) -> np.ndarray:
    """(n, 12) treble chroma minus what the last few bars already played.

    Over a vamp the groove repeats and cancels; what remains is the line on top. A sung verse
    leaves the same line in every version. A solo leaves a different one each night.
    """
    x = f.treble / (np.linalg.norm(f.treble, axis=1, keepdims=True) + 1e-6)
    x = x - x.mean(1, keepdims=True)
    n, L = len(x), int(8 / STEP)
    lags = np.arange(int(1.5 / STEP), int(reach / STEP) + 1)
    score = np.full((len(lags), n), -1.0, np.float32)
    for q, g in enumerate(lags):
        if n > g:
            d = np.concatenate([np.zeros(g), (x[g:] * x[:-g]).sum(1)])
            c = np.cumsum(np.pad(d, (L + 1, L)))
            score[q] = (c[2 * L + 1:] - c[:-2 * L - 1])[:n]
    g = lags[np.argmax(score, axis=0)]
    t = np.arange(n)
    around = np.mean([x[np.clip(t + k * g, 0, n - 1)] for k in (-3, -2, -1, 1, 2, 3)], axis=0)
    r = x - around
    return (r / (np.linalg.norm(r, axis=1, keepdims=True) + 0.15)).astype(np.float32)
