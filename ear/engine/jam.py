"""Many versions -> where this one leaves the song, peaks, changes and comes back."""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
from scipy.ndimage import gaussian_filter1d, uniform_filter1d, median_filter
from .features import Features, STEP
from .align import embed, match, likely_transpositions, similarity, melody_left_over, THR

MIN_JAM = 60.0       # seconds; a shorter departure is a solo or a dropped bar
MIN_PARTNERS = 2
BACK = 20.0          # seconds of the written melody that count as the song coming back
SLACK = 5.0          # no start is known better than this: each frame hears 4 s either side
MAX_PARTNERS = 32
NEAR = 15.0          # seconds; two places this close are the same answer
FLOOR = 0.5          # confidence below which a start is not shown
AWAY = 0.65          # of the written level; a vamp half the pack shares is already the jam


@dataclass
class JamMap:
    offset: float
    duration: float
    energy: list[int]
    start: float | None = None
    low: float | None = None
    high: float | None = None
    confidence: float = 0.0
    ret: float | None = None
    peak: float | None = None
    changes: list[dict] = field(default_factory=list)
    partners: int = 0
    support: np.ndarray | None = None
    walked: float = 0.0  # seconds the start was moved back because only the melody had left
    sure: float = 0.0    # confidence before asking whether the melody or the chords decide
    chords: float | None = None      # where the chords leave, whatever the melody did
    end: float | None = None
    paths: np.ndarray | None = None  # this version's frames in each partner's, -1 for none
    who: list[int] = field(default_factory=list)


def _runs(mask):
    d = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def two_state(w, theta, slope=6.0, switch=9.0):
    """Viterbi over {written, away}. w is the share of versions agreeing, 0-1."""
    lo = slope * (w - theta) * STEP
    n = len(w)
    back = np.zeros((n, 2), np.int8)
    s = np.array([0.0, -switch])  # a track opens in the song
    for i in range(n):
        gain = np.array([lo[i], -lo[i]])
        stay, swap = s, s[::-1] - switch / 2
        back[i] = swap > stay
        s = np.maximum(stay, swap) + gain
    st = np.zeros(n, np.int8)
    k = int(np.argmax(s))
    for i in range(n - 1, -1, -1):
        st[i] = k
        if back[i, k]:
            k = 1 - k
    return st.astype(bool)  # True = away


def _longest_away(w, theta):
    away = two_state(w, theta)
    r = [x for x in _runs(away) if (x[1] - x[0]) * STEP >= MIN_JAM and x[0] * STEP >= 20]
    return max(r, key=lambda x: x[1] - x[0]) if r else None


def pairwise(feats: list[Features], target: int, partners: list[int], embeds=None):
    E = embeds or {i: embed(feats[i]) for i in [target, *partners]}
    rows, scores = [], []
    for p in partners:
        path, sc = match(E[target], E[p], likely_transpositions(feats[target], feats[p]))
        rows.append(path); scores.append(sc / max(1, min(len(E[target]), len(E[p]))))
    return np.array(rows).reshape(len(partners), len(E[target])), np.array(scores)


def energy_curve(f: Features) -> np.ndarray:
    """One 0-100 integer per second, scaled inside this recording."""
    def unit(x):
        lo, hi = np.percentile(x, [5, 98])
        return np.clip((x - lo) / max(hi - lo, 1e-6), 0, 1)
    rms = median_filter(f.rms, 5)
    e = 0.65 * unit(rms) + 0.2 * unit(uniform_filter1d(f.flux, 9)) + 0.15 * unit(uniform_filter1d(f.centroid, 9))
    n = int(np.ceil(f.duration))
    t = np.arange(n) + 0.5
    return np.round(100 * np.interp(t, np.arange(len(e)) * STEP, uniform_filter1d(e, 5))).astype(int)


def changes(f: Features, a: float, b: float, limit=8) -> list[dict]:
    """Seconds inside [a, b] where the 24 s before and after differ most."""
    i, j = int(a / STEP), int(b / STEP)
    if (j - i) * STEP < 60:
        return []
    L = int(24 / STEP)
    def novelty(x):
        x = np.asarray(x, float)
        c = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, axis=0)])
        out = np.zeros(len(x))
        for t in range(max(i, 1) + L // 2, min(j, len(x)) - L // 2):
            u = max(i, t - L); v = min(j, t + L)
            out[t] = np.linalg.norm((c[t] - c[u]) / (t - u) - (c[v] - c[t]) / (v - t))
        return gaussian_filter1d(out, 4 / STEP / 2)
    chroma = f.treble + f.bass
    chroma = chroma / (chroma.sum(1, keepdims=True) + 1e-6)
    mel = f.mel - f.mel.mean(1, keepdims=True)
    parts = {"harmony": novelty(chroma), "texture": novelty(mel / (mel.std() + 1e-6)), "tempo": novelty(f.pulse)}
    z = {}
    for k, v in parts.items():
        w = v[i:j]; w = w[w > 0]
        med = np.median(w) if len(w) else 0
        mad = np.median(abs(w - med)) if len(w) else 1
        z[k] = (v - med) / (1.48 * mad + 1e-6)
    tot = np.max(np.stack(list(z.values())), axis=0)
    picks = []
    for t in np.argsort(-tot):
        if tot[t] < 2.5 or len(picks) >= limit:
            break
        if i <= t < j and all(abs(t - q) * STEP >= 30 for q in picks):
            picks.append(int(t))
    out = [{"sec": round(t * STEP, 1), "kind": max(z, key=lambda k: z[k][t]),
            "strength": round(float(np.clip(tot[t] / 8, 0, 1)), 2)} for t in picks]
    return sorted(out, key=lambda c: c["sec"])


def song_offset(paths: np.ndarray) -> float:
    """First second of the song's own music: where versions first agree, traced back."""
    est = []
    for p in paths:
        i = np.nonzero(p >= 0)[0]
        if len(i):
            est.append(i[0])
    return float(np.percentile(est, 25) * STEP) if est else 0.0


def recurs(e: np.ndarray, w: np.ndarray, level: float) -> np.ndarray:
    """Frames replaying, for a phrase or more, something this version already played as written.

    Some nights carry an extra chorus. Few other versions line up with it, yet it is still the
    song. Used only together with some agreement from the pack, because a jam may also run
    over the chorus chords.
    """
    n = len(e); L = int(14 / STEP)
    out = np.zeros(n, bool)
    src = w >= 0.85 * level
    s = similarity(e, e)
    for lag in range(int(12 / STEP), n - L):
        d = np.diagonal(s, -lag)                      # frame t against t - lag
        ok = uniform_filter1d(d, L) > THR + 0.5
        for a, b in _runs(ok & src[:n - lag]):
            out[lag + max(0, a - L // 2):lag + b + L // 2] = True
    return out


def line_agreement(feats, target, partners, paths, lines=None) -> np.ndarray:
    """Per frame: does the melody, groove removed, still match the other versions? Chance is 0."""
    lines = lines if lines is not None else {}
    for i in [target, *partners]:
        if i not in lines:
            lines[i] = melody_left_over(feats[i])
    a = lines[target]
    tot, cnt = np.zeros(len(a)), np.zeros(len(a))
    for p, path in zip(partners, paths):
        i = np.nonzero(path >= 0)[0]
        # Half a second of slack: the path is only as fine as the grid.
        b = lines[p]
        s = np.max([(a[i] * b[np.clip(path[i] + d, 0, len(b) - 1)]).sum(1) for d in (-1, 0, 1)], axis=0)
        null = np.max([(a[i] * b[np.clip(path[i] + d, 0, len(b) - 1)]).sum(1) for d in (-29, -28, -27)], axis=0)
        tot[i] += s - null.mean() if len(i) else 0
        cnt[i] += 1
    k = int(12 / STEP)
    return uniform_filter1d(tot, k) / np.maximum(uniform_filter1d(cnt, k), 1e-3) * (uniform_filter1d(cnt, k) > 0.2)


def leave_vamp(line: np.ndarray, first: int, start: int, w=None, level=1.0) -> tuple[int, float]:
    """Walk back from a jam start over a groove whose top line no longer agrees.

    A solo inside the song also loses the melody, but then every version comes back to it.
    So the walk stops at the last place the written melody returned.

    Returns the earlier frame and how clear the change is there (1 clear, 0 no telling).
    """
    if start - first < int(40 / STEP):
        return start, 1.0
    ref = np.percentile(line[first:start], 75)
    if ref < 0.05:
        return start, 0.5       # tapes too rough to follow a melody: say less
    # Best single split of [first, start) into agreeing then not.
    x = line[first:start] - 0.5 * ref
    c = np.cumsum(x)
    k = int(np.argmax(c))
    v = first + k + 1
    held = uniform_filter1d(line, int(BACK / STEP)) >= 0.7 * ref
    if w is not None:
        held &= uniform_filter1d(w, int(BACK / STEP)) >= 0.7 * level
    back = np.nonzero(held[v + int(BACK / STEP):start])[0]
    if len(back):
        v = v + int(BACK / STEP) + int(back[-1]) + 1
    if (start - v) * STEP < 10:
        return start, 1.0
    drop = (line[first:v].mean() - line[v:start].mean()) / ref
    return v, float(np.clip(drop, 0, 1))


def known_before(known: np.ndarray, jam: float) -> float:
    """How sure the pack is that the song itself came right before the jam (0-1).

    The jam follows the last written passage before the longest open stretch. So the minute
    before it must be written music, a minute of the song must be known in all, and no
    earlier gap may rival the jam. A shorter gap that the song returns from is no mark
    against it.
    """
    n = int(60 / STEP)
    if not len(known):
        return 0.0
    gap = max((b - a for a, b in _runs(~known)), default=0) * STEP
    return float(np.mean(known[-n:]) * min(1.0, known.sum() / n) * np.clip(2 * (1 - gap / max(jam, 1e-6)), 0, 1))


def analyze(feats: list[Features], target: int, partners: list[int], embeds=None, seed=0, lines=None) -> JamMap:
    f = feats[target]
    base = JamMap(0.0, f.duration, energy_curve(f).tolist())
    partners = [p for p in partners if p != target][:MAX_PARTNERS]
    if len(partners) < MIN_PARTNERS:
        base.partners = len(partners)
        return base
    paths, q = pairwise(feats, target, partners, embeds)
    # A partner that shares almost nothing is a mislabeled track or a ruined tape.
    share = (paths >= 0).sum(1) * STEP
    good = share >= 45
    paths, q, partners = paths[good], q[good], [p for p, g in zip(partners, good) if g]
    base.partners = len(partners)
    if len(partners) < MIN_PARTNERS:
        return base
    hit = paths >= 0

    def pack(idx):
        w = gaussian_filter1d(hit[idx].mean(0).astype(float), 1.0 / STEP)
        core = np.sort(w)[-max(1, int(min(120, 0.2 * f.duration) / STEP)):]
        return w, float(np.median(core))  # how strongly the pack agrees when it does

    e_t = embeds[target] if embeds else embed(f)
    again = recurs(e_t, *pack(np.arange(len(partners))))

    def solve(idx):
        w, level = pack(idx)
        w = np.where(again & (w >= 0.25 * level), np.maximum(w, 0.9 * level), w)
        seg = _longest_away(w, AWAY * level)
        return w, level, seg

    w, level, seg = solve(np.arange(len(partners)))
    base.support = w
    base.offset = song_offset(paths)
    line = line_agreement(feats, target, partners, paths, lines)
    first = int(base.offset / STEP)
    if seg is None:
        # No version ever left the others' chords. The melody may still have: a jam that
        # stays on one groove everywhere, short enough that it never drifted off.
        ref = np.percentile(line[first:], 75) if len(line) > first else 0
        if ref < 0.05:
            return base
        seg = _longest_away(np.clip(line / ref, 0, 1), 0.4)
        if seg is None:
            return base
        by_line = seg
    else:
        by_line = None
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(60):
        _, _, s = solve(rng.integers(0, len(partners), len(partners)))
        boots.append(np.nan if s is None else s[0] * STEP)
    if by_line is not None:
        boots = [seg[0] * STEP] * len(boots)
    boots = np.array(boots)
    start = seg[0] * STEP
    ok = boots[~np.isnan(boots)]
    if len(ok) == 0:
        return base
    lo, hi = np.percentile(ok, [10, 90])
    i = seg[0]
    before = w[max(0, i - int(25 / STEP)):i].mean() if i else 0
    after = w[i:i + int(40 / STEP)].mean()
    contrast = np.clip((before - after) / max(level, 1e-6), 0, 1)
    if by_line is not None:  # one witness instead of two: judged on the melody, and marked down
        a, b = seg
        contrast = 0.6 * np.clip((line[first:a].mean() - line[a:b].mean()) / ref, 0, 1) if a > first else 0.0
    near = np.mean(np.abs(np.nan_to_num(boots, nan=1e9) - start) <= 15)
    crowd = crowded(len(partners))
    opening = known_before(w[first:i] >= 0.5 * level, (seg[1] - i) * STEP)
    base.confidence = float(np.round(near * contrast ** 0.5 * crowd * opening * np.clip(level / 0.6, 0, 1), 3))
    v, clear = leave_vamp(line, first, i, w, level)
    base.sure, base.chords, base.end = base.confidence, start, seg[1] * STEP
    base.paths, base.who = paths.astype(np.int32), partners
    if (i - v) * STEP > NEAR:      # closer than that, the two readings are one answer
        base.confidence = round(base.confidence * clear, 3)
    if v < i:
        base.walked = (i - v) * STEP
        lo, start = min(lo, v * STEP), v * STEP
    return place(base, f, start, lo, hi)


def peak(energy, start: float, stop: float) -> float | None:
    """The loudest 20 seconds inside the jam, by their middle; none of the written song counts."""
    a, b = int(np.ceil(start)) + 10, min(int(stop), len(energy)) - 10
    if b <= a:
        return None
    return float(a + np.argmax(uniform_filter1d(np.array(energy, float), 20)[a:b]))


def place(m: JamMap, f: Features, start: float, lo: float, hi: float) -> JamMap:
    """Put the jam's start here, and find its peak and changes from there."""
    m.start, m.low, m.high = start, float(max(0, min(lo, start - SLACK))), float(min(f.duration, max(hi, start + SLACK)))
    m.ret = m.end if m.end < f.duration - 15 else None
    stop = m.ret or f.duration
    m.peak = peak(m.energy, start, stop)
    m.changes = [c for c in changes(f, start, stop) if c["sec"] > start + 10]
    return m


DISPUTE = 45.0       # seconds of shared chords under a melody of its own worth arguing over
FIXED, LOOSE = 8.0, 15.0   # seconds of spread in a stretch's length: written, improvised


def crowded(n: int) -> float:
    """How far to trust a start by the number of versions behind it."""
    return float(1 - np.exp(-n / 4))


def few(maps: dict[int, JamMap]) -> None:
    """Show, at the floor and no higher, a start held back only because few versions back it.

    Tested on well-taped songs cut down to 3 to 9 partners, 10 minutes and up
    (docs/ear/SPARSE.md), so it reaches no further than that. Runs last: every other
    factor has been multiplied in by then.
    """
    for m in maps.values():
        if m.start is not None and 3 <= m.partners <= 9 and m.duration - m.offset >= 600:
            if m.confidence < FLOOR <= m.confidence / crowded(m.partners):
                m.confidence = FLOOR


def stretch(m: JamMap, a: float, b: float) -> float | None:
    """How much the length of [a, b] varies among the versions that play it: middle half, seconds."""
    a, b = int(a / STEP), int(b / STEP)
    d = []
    for p in m.paths:
        x = np.nonzero(p[max(0, a - 20):a + 30] >= 0)[0]
        y = np.nonzero(p[max(0, b - 30):b + 20] >= 0)[0]
        if len(x) and len(y):
            u, v = max(0, a - 20) + x[0], max(0, b - 30) + y[-1]
            d.append(((p[v] - v) - (p[u] - u)) * STEP)
    return float(np.subtract(*np.percentile(d, [75, 25]))) if len(d) >= 5 else None


def carried(m: JamMap, starts: dict[int, float]) -> list[float]:
    """Other versions' jam starts in this one's clock, where both still play the song."""
    at = []
    for p, w in zip(m.paths, m.who):
        k = np.nonzero(p >= 0)[0]
        if w in starts and len(k):
            n = k[np.argmin(abs(p[k] * STEP - starts[w]))]
            if abs(p[n] * STEP - starts[w]) <= 5:
                at.append(float(n * STEP))
    return at


def second_opinion(maps: dict[int, JamMap]) -> None:
    """A start is worth less when versions that line up with this one start elsewhere."""
    got = {i: m for i, m in maps.items() if m.start is not None and m.paths is not None}
    starts = {i: m.start for i, m in got.items()}
    for m in got.values():
        at = np.array(carried(m, starts))
        if len(at):
            agree = int(np.sum(abs(at - m.start) <= NEAR))
            # Under five voices, each counts for less, but one that disagrees still counts.
            share = agree / len(at) if len(at) >= 5 else (agree + 1.6) / (len(at) + 2)
            m.confidence = round(m.confidence * float(np.clip((share - 0.5) / 0.3, 0, 1)), 3)


def settle(maps: dict[int, JamMap], load) -> float | None:
    """Versions of one song should tell one story about where its jam begins.

    Some songs hold a groove after the last verse: chords every version shares under a melody
    none does. One version alone cannot say if that is song or jam. Together they can: a
    written passage lasts the same every night, an improvised one does not. Returns the
    typical spread of the disputed stretch, or None when there was no dispute.
    """
    got = {i: m for i, m in maps.items() if m.start is not None and m.paths is not None}
    early = {i: m for i, m in got.items() if m.walked >= DISPUTE}
    if len(got) < 4 or len(early) < max(2, 0.2 * len(got)):
        return None
    begun = {i: m.start for i, m in early.items()}
    widths = [x for m in early.values() if (x := stretch(m, m.start, m.chords)) is not None]
    spread = float(np.median(widths)) if len(widths) >= 3 else (FIXED + LOOSE) / 2
    if FIXED < spread < LOOSE:
        for m in got.values():
            m.confidence = 0.0
        return spread
    for i, m in got.items():
        if spread <= FIXED:
            if i in early:
                m.confidence = m.sure
                place(m, load(i), m.chords, m.chords, m.chords)
            continue
        # Where the early versions leave the melody, carried over to this one's clock.
        at = carried(m, begun)
        if len(at) < 3:
            if i not in early:
                m.confidence = 0.0
            continue
        mid, (lo, hi) = float(np.median(at)), np.percentile(at, [10, 90])
        if i in early:
            mid = m.start
        elif mid >= m.chords:
            continue        # it left the chords first: that start stands
        m.confidence = round(m.sure * float(np.mean(abs(np.array(at) - mid) <= 10)), 3)
        place(m, load(i), mid, lo, hi)
    return spread
