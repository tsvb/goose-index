"""Stress bench on made-up songs. `python -m tests.bench` ~1 min on 4 cores. Bugs only, not accuracy."""
import sys, copy, pickle
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from engine.features import extract
from engine.jam import analyze
from tests.synth import song, version

CASES = {
    "clean": {}, "noisy": {"snr": 0}, "fast-slow": {"drift": .09}, "key-change": {"rekey": True},
    "extra-chorus": {"extra": True}, "few": {"n": 4}, "long-jams": {"long": True}, "early-jam": {"first": True},
    "shared-vamp": {"vamp": True},  # known weak spot: every version opens its jam on one groove
}


CACHE = Path("data/synth")  # synthetic features, gitignored; delete after changing features.py or synth.py


def make(name, seed):
    p = CACHE / f"{name}-{seed}.pkl"
    if p.exists():
        return pickle.loads(p.read_bytes())
    v = _make(name, seed)
    CACHE.mkdir(parents=True, exist_ok=True); p.write_bytes(pickle.dumps(v))
    return v


def _make(name, seed):
    o = CASES[name]; r = np.random.default_rng(seed); s0 = song(seed)
    F, truth = [], []
    for i in range(o.get("n", 8)):
        s = copy.deepcopy(s0)
        if o.get("drift"): s["beat"] *= r.uniform(1 - o["drift"], 1 + o["drift"])
        if o.get("rekey") and i % 2: s["key"] = (s["key"] + 2) % 12
        if o.get("extra") and i % 2: s["head"] = s["head"] + s["head"][12:20]
        if o.get("first") and i % 3 == 0:  # a second, shorter solo break inside the song
            s["head"] = s["head"][:20] + [("I", [int(r.choice(s["scale"])) for _ in range(8)]) for _ in range(12)] + s["head"][20:]
        y, st, _ = version(s, seed * 100 + i, jam=r.uniform(300, 600) if o.get("long") else None,
                           vamp=o.get("vamp", bool(i % 2)), returns=i % 4 != 3, snr=o.get("snr", 12))
        F.append(extract(y)); truth.append(st)
    return F, truth


def one(a):
    name, seed = a
    F, truth = make(name, seed)
    out = []
    for i in range(len(F)):
        m = analyze(F, i, [j for j in range(len(F)) if j != i])
        out.append((name, np.nan if m.start is None else m.start - truth[i], m.confidence))
    return out


if __name__ == "__main__":
    names = sys.argv[1:] or list(CASES)
    with ProcessPoolExecutor(4) as ex:
        res = [x for r in ex.map(one, [(n, s) for n in names for s in (11, 12)]) for x in r]
    for n in names:
        e = np.array([x[1] for x in res if x[0] == n]); c = np.array([x[2] for x in res if x[0] == n])
        hit = np.abs(np.nan_to_num(e, nan=1e9)) <= 15
        t = c >= .5
        print(f"{n:13s} n={len(e):3d} within15={hit.mean():.2f} median={np.nanmedian(e):+6.1f}s none={np.isnan(e).sum()} shown={t.mean():.2f} right|shown={hit[t].mean() if t.any() else float('nan'):.2f}")
