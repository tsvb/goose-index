"""Does the ranker beat track length? Train on the past, test on later years.

    python -m rank.evaluate                 # walk-forward on development years, 2021-2025
    python -m rank.evaluate --final         # the sealed stretch, 2026; run once, then logged

SEALED STRETCH: every show dated 2026-01-01 or later. Model choices were made on 2021-2025
only. `--final` writes ear/rank/final_result.json and refuses to run a second time.

"Unpicked" is only a no up to the pick frontier, the date of the newest show with a pick.
`--frontier-days N` also drops the N days before it, in case editors are still catching up.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from .data import DEFAULT_CSV, load
from .features import build
from .model import Ranker, load_audio

FINAL_START = date(2026, 1, 1)
TRAIN_START = date(2019, 1, 1)      # the first pick is on a January 2019 show
DEV_YEARS = [2021, 2022, 2023, 2024, 2025]
FLOORS = [0, 600, 900]
KS = [25, 50, 100]
RESULT = Path(__file__).with_name("final_result.json")


def frontier(rows, days=0) -> date:
    return max(r["date"] for r in rows if r["pick"]) - timedelta(days=days)


def metrics(y, s, year=None) -> dict:
    """Pooled metrics, plus auc_yr / ap_yr: the mean over years scored one at a time. The
    second pair is the fairer reading here, since each year is scored by its own model."""
    out = {"auc": roc_auc_score(y, s), "ap": average_precision_score(y, s)}
    if year is not None:
        ks = [year == v for v in np.unique(year)]
        ks = [k for k in ks if 0 < y[k].sum() < k.sum()]
        out["auc_yr"] = float(np.mean([roc_auc_score(y[k], s[k]) for k in ks]))
        out["ap_yr"] = float(np.mean([average_precision_score(y[k], s[k]) for k in ks]))
    order = np.argsort(-s, kind="stable")
    for k in KS:
        out[f"p@{k}"] = float(y[order[:k]].mean()) if len(y) >= k else float("nan")
    return out


def paired_bootstrap(y, a, b, groups, year=None, reps=2000, seed=1) -> dict:
    """95% interval for metric(a) - metric(b), resampling whole shows."""
    rng = np.random.default_rng(seed)
    idx = defaultdict(list)
    for i, g in enumerate(groups):
        idx[g].append(i)
    idx = [np.array(v) for v in idx.values()]
    diffs = defaultdict(list)
    for _ in range(reps):
        pick = np.concatenate([idx[j] for j in rng.integers(0, len(idx), len(idx))])
        if y[pick].min() == y[pick].max():
            continue
        t = None if year is None else year[pick]
        ma, mb = metrics(y[pick], a[pick], t), metrics(y[pick], b[pick], t)
        for m in ma:
            diffs[m].append(ma[m] - mb[m])
    pa, pb = metrics(y, a, year), metrics(y, b, year)
    return {m: {"ranker": pa[m], "length": pb[m], "diff": pa[m] - pb[m],
                "lo": float(np.nanpercentile(v, 2.5)), "hi": float(np.nanpercentile(v, 97.5))}
            for m, v in diffs.items()}


def walk(rows, X, A, years, end):
    """Score each year with a model trained only on earlier years."""
    y = np.array([r["pick"] for r in rows])
    d = [r["date"] for r in rows]
    timed = np.array([r["sec"] == r["sec"] for r in rows])
    score = np.full(len(rows), np.nan)
    for yr in years:
        tr = timed & np.array([TRAIN_START <= t < date(yr, 1, 1) for t in d])
        te = timed & np.array([t.year == yr and t <= end for t in d])
        if te.any():
            m = Ranker().fit(X[tr], y[tr], A[tr], [t for t, k in zip(d, tr) if k])
            score[te] = m.score(X[te], A[te])
    return score


def report(rows, score, reps=2000) -> dict:
    ok = np.isfinite(score)
    y = np.array([r["pick"] for r in rows])
    sec = np.array([r["sec"] for r in rows])
    show = np.array([r["show"] for r in rows])
    year = np.array([r["date"].year for r in rows])
    out = {}
    for floor in FLOORS:
        k = ok & (sec >= floor)
        out[f">={floor // 60}min" if floor else "all"] = {
            "n": int(k.sum()), "picks": int(y[k].sum()), "shows": len(set(show[k])),
            **paired_bootstrap(y[k], score[k], sec[k], show[k], year[k], reps)}
    return out


def show_table(rep):
    for pop, r in rep.items():
        print(f"\n{pop}: {r['n']} performances, {r['picks']} picks, {r['shows']} shows")
        print("  metric   ranker  length    diff   95% interval")
        for m in ["auc", "ap", "auc_yr", "ap_yr"] + [f"p@{k}" for k in KS]:
            v = r[m]
            print(f"  {m:7s}  {v['ranker']:.3f}   {v['length']:.3f}   {v['diff']:+.3f}"
                  f"   [{v['lo']:+.3f}, {v['hi']:+.3f}]")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    ap.add_argument("--maps", nargs="*", default=[])
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--frontier-days", type=int, default=0)
    ap.add_argument("--label-delay", type=int, default=0)
    ap.add_argument("--reps", type=int, default=2000)
    a = ap.parse_args(argv)
    rows = load(a.csv)
    if not a.final:
        rows = [r for r in rows if r["date"] < FINAL_START]
        rep = _run(rows, a, DEV_YEARS, a.frontier_days, a.label_delay)
        show_table(rep)
        return rep
    if RESULT.exists():
        raise SystemExit(f"the sealed stretch was already opened; see {RESULT}")
    out = {"opened": date.today().isoformat(), "stretch": f"shows from {FINAL_START}"}
    for days in (0, 60, 120):
        out[f"frontier minus {days} days"] = _run(rows, a, [2026], days, 0)
    out["pick history delayed 180 days"] = _run(rows, a, [2026], 0, 180)
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    for k, v in out.items():
        if isinstance(v, dict):
            print(f"\n== {k}")
            show_table(v)
    return out


def _run(rows, a, years, days, delay):
    X = build(rows, delay)
    A = load_audio(a.maps, rows)
    return report(rows, walk(rows, X, A, years, frontier(rows, days)), a.reps)


if __name__ == "__main__":
    main()
