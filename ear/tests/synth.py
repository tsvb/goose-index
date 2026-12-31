"""Made-up songs with known jam starts. For finding bugs only: passing says nothing about Goose."""
import numpy as np
from scipy.signal import oaconvolve
from engine.features import SR

CH = {"I": (0, 4, 7), "ii": (2, 5, 9), "iii": (4, 7, 11), "IV": (5, 9, 0), "V": (7, 11, 2), "vi": (9, 0, 4), "bVII": (10, 2, 5)}


def tone(midi, n, rng, bright):
    t = np.arange(n) / SR
    f = 440 * 2 ** ((midi - 69) / 12)
    y = sum(bright ** k / (k + 1) * np.sin(2 * np.pi * f * (k + 1) * t + rng.uniform(0, 6)) for k in range(4))
    return y * np.exp(-t * 1.2)


def bar(chord, melody, key, beat, rng, bright, loud, det):
    n = int(4 * beat * SR); y = np.zeros(n)
    for p in CH[chord]:
        y += 0.25 * tone(57 + key + p + det, n, rng, bright)
    y += 0.5 * tone(33 + key + CH[chord][0] + det, n, rng, 0.4)
    m = n // len(melody)
    for i, p in enumerate(melody):
        if p is not None:
            y[i * m:(i + 1) * m] += 0.4 * tone(69 + key + p + det, m, rng, bright)
    for b in range(4):
        a = int(b * beat * SR); k = min(1200, n - a)
        y[a:a + k] += 0.35 * rng.normal(size=k) * np.exp(-np.arange(k) / 250)
    return y * loud


def song(seed):
    r = np.random.default_rng(seed)
    names = list(CH); scale = [0, 2, 4, 7, 9, 11, 12]
    sec = lambda n: [(names[r.integers(7)], [None if r.random() < .2 else int(r.choice(scale)) for _ in range(4)]) for _ in range(n)]
    intro, verse, chorus, tag = sec(4), sec(8), sec(8), sec(4)
    return dict(key=int(r.integers(12)), beat=60 / r.uniform(85, 130), head=intro + verse + chorus + verse + chorus + tag, tail=chorus + tag, scale=scale)


def version(s, seed, jam=None, vamp=True, returns=True, snr=12):
    """-> (audio, true jam start or None, true return or None)"""
    r = np.random.default_rng(seed)
    jam = r.uniform(70, 260) if jam is None else jam
    beat = s["beat"] * r.uniform(0.96, 1.04); det = r.uniform(-.35, .35); br = r.uniform(.3, .7)
    crowd = r.uniform(2, 25)
    out = [np.zeros(int(crowd * SR))]; t = len(out[0]) / SR
    def play(ch, mel, loud):
        nonlocal t
        y = bar(ch, mel, s["key"], beat, r, br, loud, det); out.append(y); t += len(y) / SR
    for ch, mel in s["head"]: play(ch, mel, .6)
    start = t if jam else None
    grid = ["I", "bVII"] if vamp else [list(CH)[r.integers(7)] for _ in range(4)]
    k = 0
    while jam and t - start < jam:
        if k and k % 24 == 0: grid = [list(CH)[r.integers(7)] for _ in range(r.integers(1, 4))]
        play(grid[k % len(grid)], [None if r.random() < .3 else int(r.choice(s["scale"])) for _ in range(8)], .5 + .5 * np.sin(np.pi * min(1, (t - start) / jam)))
        k += 1
    ret = None
    if returns:
        ret = t if jam else None
        for ch, mel in s["tail"]: play(ch, mel, .7)
    out.append(np.zeros(int(r.uniform(1, 10) * SR)))
    y = np.concatenate(out)
    noise = np.convolve(r.normal(size=len(y)), np.ones(4) / 4, "same")
    y = oaconvolve(y, np.exp(-np.arange(2500) / 700) * r.normal(size=2500) * .15 + np.eye(1, 2500)[0], "same")
    y += noise * np.sqrt(np.mean(y ** 2) / np.mean(noise ** 2)) * 10 ** (-snr / 20)
    return (y / np.max(abs(y)) * .7).astype(np.float32), start, ret
