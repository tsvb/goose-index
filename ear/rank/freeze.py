"""Freeze the ranking, then confirm it on picks the editors had not made yet.

    python -m rank.freeze freeze                              # writes rank/freezes/<utc time>/
    python -m rank.freeze confirm --dir rank/freezes/<...>    # later, with a fresh pull
    python -m rank.freeze power                               # picks and months needed
    python -m rank.freeze current                             # data/rank/current.csv, unfrozen

No sound is used. Tested on 2022-2025, each year scored from earlier ones, seven ways of
adding sound changed the AUC at 10 minutes and up by -0.001 to +0.004, none of them clearly
above zero. `--sound MAPS` is there for further tests.

`freeze` stores two things. (1) A ranking of every timed, unpicked performance. Each is
scored by a model that never saw its own show, because "unpicked" is exactly what may change.
(2) The fitted model, for shows that had not been played or timed yet. `confirm` checks the
hashes before it uses either.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.metrics import roc_auc_score

from .data import EAR, load, pull
from .evaluate import DEV_YEARS, FINAL_START, RESULT, TRAIN_START, frontier, walk
from .features import build
from .model import Ranker, load_audio

FREEZES = Path(__file__).with_name("freezes")
# The deciding comparison: AUC among performances of 15 minutes or longer. Chosen before any
# freeze, because on past years it settles soonest; 10 minutes or longer is reported beside it.
FLOOR, SECOND_FLOOR = 900, 600
MIN_PICKS = 150        # below this many new picks at FLOOR, `confirm` gives counts only
FOLDS = 10
PINNED = ("rank",)     # plus the engine, whose maps feed the score, when sound is used


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_hashes(sound: bool) -> dict[str, str]:
    """Every Python file the scores depend on, by path under ear/."""
    return {str(p.relative_to(EAR)): sha(p)
            for d in PINNED + (("engine",) if sound else ()) for p in sorted((EAR / d).rglob("*.py"))}


def _git(*args) -> str:
    return subprocess.run(["git", "-C", str(EAR), *args], capture_output=True,
                          text=True).stdout.strip()


def crossfit(rows, X, A, y, train, want) -> np.ndarray:
    """Score `want` rows with models fitted on `train` rows of other shows."""
    shows = sorted({r["show"] for r in rows})
    fold_of = {s: int(hashlib.sha256(s.encode()).hexdigest(), 16) % FOLDS for s in shows}
    fold = np.array([fold_of[r["show"]] for r in rows])
    d = [r["date"] for r in rows]
    out = np.full(len(rows), np.nan)
    for k in range(FOLDS):
        te = want & (fold == k)
        tr = train & (fold != k)
        if te.any():
            m = Ranker().fit(X[tr], y[tr], A[tr], [t for t, ok in zip(d, tr) if ok])
            out[te] = m.score(X[te], A[te])
    return out


def freeze(rows, maps, out: Path, data_sha: str) -> dict:
    clean = not _git("status", "--porcelain", "--", str(EAR))     # before writing anything
    X, A = build(rows), load_audio(maps, rows)
    y = np.array([r["pick"] for r in rows])
    timed = np.array([r["sec"] == r["sec"] for r in rows])
    front = frontier(rows)
    train = timed & np.array([TRAIN_START <= r["date"] <= front for r in rows])
    want = timed & (y == 0)
    score = crossfit(rows, X, A, y, train, want)
    model = Ranker().fit(X[train], y[train], A[train],
                         [r["date"] for r, k in zip(rows, train) if k])
    order = sorted(np.flatnonzero(want), key=lambda i: (-score[i], rows[i]["uid"]))
    out.mkdir(parents=True, exist_ok=False)
    joblib.dump(model, out / "model.joblib")
    man = {
        "frozenAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gitCommit": _git("rev-parse", "HEAD"),
        "gitClean": clean,
        "python": platform.python_version(), "sklearn": sklearn.__version__,
        "code": code_hashes(bool(maps)),
        "model": sha(out / "model.joblib"),
        "maps": {Path(p).name: sha(p) for p in maps},
        "audioInUse": model.audio.on,
        "data": data_sha,
        "pickFrontier": front.isoformat(),
        "alreadyPicked": sorted(r["uid"] for r in rows if r["pick"]),
        "untimed": sorted(r["uid"] for r, k in zip(rows, timed) if not k and not r["pick"]),
        "ranking": [{"uniqueId": rows[i]["uid"], "show": rows[i]["show"],
                     "sec": rows[i]["sec"], "score": round(float(score[i]), 6)}
                    for i in order],
    }
    (out / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    return man


def current(rows, maps, out: Path) -> int:
    """Today's score for every timed performance, picked or not, for the try page. No
    performance is scored by a model that saw its own show's picks."""
    X, A = build(rows), load_audio(maps, rows)
    y = np.array([r["pick"] for r in rows])
    timed = np.array([r["sec"] == r["sec"] for r in rows])
    front = frontier(rows)
    train = timed & np.array([TRAIN_START <= r["date"] <= front for r in rows])
    score = crossfit(rows, X, A, y, train, timed)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("unique_id,score\n")
        f.writelines(f"{rows[i]['uid']},{score[i]:.6f}\n" for i in np.flatnonzero(timed))
    return int(timed.sum())


def strat_auc(y, s, stratum) -> float:
    """AUC over pick/non-pick pairs inside each stratum, weighted by its picks."""
    num = den = 0.0
    for v in np.unique(stratum):
        k = stratum == v
        n = y[k].sum()
        if 0 < n < k.sum():
            num += n * roc_auc_score(y[k], s[k])
            den += n
    return num / den if den else float("nan")


def compare(y, s, length, show, stratum, reps=4000, seed=1) -> dict:
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(show == g) for g in np.unique(show)]
    diffs = []
    for _ in range(reps):
        i = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        diffs.append(strat_auc(y[i], s[i], stratum[i]) - strat_auc(y[i], length[i], stratum[i]))
    a, b = strat_auc(y, s, stratum), strat_auc(y, length, stratum)
    lo, hi = np.nanpercentile(diffs, [2.5, 97.5])
    return {"ranker": a, "length": b, "diff": a - b, "lo": float(lo), "hi": float(hi)}


def confirm(man: dict, folder: Path, rows, maps=(), min_picks=MIN_PICKS, reps=4000) -> dict:
    picked, front = set(man["alreadyPicked"]), frontier(rows)
    now = {r["uid"]: r for r in rows}
    frozen = {e["uniqueId"]: e for e in man["ranking"]}
    # old: ranked at the freeze. new: played or timed since, scored by the frozen model.
    recs = [(now[u]["pick"], e["score"], e["sec"], e["show"], 0)
            for u, e in frozen.items() if u in now]
    changed = sorted(k for k, v in code_hashes(bool(man["maps"])).items() if man["code"].get(k) != v)
    changed += sorted(k for k in man["code"] if not (EAR / k).exists())
    ok = not changed and sha(folder / "model.joblib") == man["model"]
    if ok:
        model = joblib.load(folder / "model.joblib")
        X, A = build(rows), load_audio(maps, rows)
        new = np.array([r["uid"] not in frozen and r["uid"] not in picked
                        and r["sec"] == r["sec"] and r["date"] <= front for r in rows])
        if new.any():
            for i, p in zip(np.flatnonzero(new), model.score(X[new], A[new])):
                recs.append((rows[i]["pick"], p, rows[i]["sec"], rows[i]["show"], 1))
    y, s, L, show, st = (np.array(c) for c in zip(*recs))
    everything = (y, s, L, show, st)
    y, s, L, show, st = (c[L >= FLOOR] for c in everything)
    out = {
        "minutesOrLonger": FLOOR // 60,
        "newPicksOnFrozenList": int(y[st == 0].sum()), "newPicksOnLaterShows": int(y[st == 1].sum()),
        "newPicksAnyLength": sum(r["pick"] and r["uid"] not in picked for r in rows),
        "newPicksWithNoLengthYet": sum(r["pick"] and r["uid"] not in picked
                                       and r["sec"] != r["sec"] for r in rows),
        "picksWithdrawn": sum(u in now and not now[u]["pick"] for u in picked),
        "minimumPicks": min_picks, "codeUnchanged": ok, "changedFiles": changed,
    }
    if y.sum() < min_picks:
        out["verdict"] = "too few new picks to compare; no scores shown"
        return out
    out["auc"] = compare(y, s, L, show, st, reps)
    out["byGroup"] = {n: compare(y[st == k], s[st == k], L[st == k], show[st == k],
                                 st[st == k], reps)
                      for k, n in ((0, "frozen list"), (1, "later shows"))
                      if 0 < y[st == k].sum() < (st == k).sum()}
    out[f"secondary{SECOND_FLOOR // 60}minAuc"] = compare(
        *(c[everything[2] >= SECOND_FLOOR] for c in everything), reps)
    lo, hi = out["auc"]["lo"], out["auc"]["hi"]
    out["verdict"] = ("the ranker beats length" if lo > 0 else
                      "length beats the ranker" if hi < 0 else "not settled either way")
    return out


def power(rows, sizes=(50, 100, 150, 200, 300, 400, 600), reps=1500, seed=3) -> dict:
    """Resample whole shows from held-out years, scored by past-only models, to see how
    often a sample of a given number of new picks would have a 95% interval above zero."""
    years = DEV_YEARS + ([2026] if RESULT.exists() else [])
    if 2026 not in years:
        rows = [r for r in rows if r["date"] < FINAL_START]
    X = build(rows)
    sc = walk(rows, X, load_audio([], rows), years, frontier(rows))
    y, L = np.array([r["pick"] for r in rows]), np.array([r["sec"] for r in rows])
    yr = np.array([r["date"].year for r in rows])
    show = np.array([r["show"] for r in rows])
    ok = np.isfinite(sc) & (L >= FLOOR)
    by_year = {v: [np.flatnonzero(ok & (show == g)) for g in np.unique(show[ok & (yr == v)])]
               for v in years}
    per_show = {v: sum(y[i].sum() for i in g) / len(g) for v, g in by_year.items()}
    rng = np.random.default_rng(seed)

    def draw(g, n):
        i = np.concatenate([g[j] for j in rng.integers(0, len(g), n)])
        return roc_auc_score(y[i], sc[i]) - roc_auc_score(y[i], L[i])

    table = []
    for n in sizes:
        d, z = [], []
        for v, g in by_year.items():
            e = np.array([draw(g, max(2, round(n / per_show[v]))) for _ in range(reps // len(years))])
            d.append(e); z.append(np.full(len(e), e.std()))
        d, z = np.concatenate(d), np.concatenate(z)
        table.append({"picks": n, "meanDiff": float(d.mean()), "sd": float(z.mean()),
                      "power": float(np.mean(d > 1.96 * z)),
                      "powerIfHalf": float(np.mean(d - d.mean() / 2 > 1.96 * z))})
    months = Counter((r["date"].year, r["date"].month) for r in rows
                     if r["pick"] and r["sec"] >= FLOOR and r["date"].year in years)
    span = {v: 12 if v < 2026 else max(r["date"] for r in rows).timetuple().tm_yday / 30.44
            for v in years}
    return {"heldOutYears": years, "table": table, "picksPerMonth": {
        v: round(sum(c for (a, _), c in months.items() if a == v) / span[v], 1) for v in years},
        "overall": round(sum(months.values()) / sum(span.values()), 1)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["freeze", "confirm", "power", "current"])
    ap.add_argument("--csv", type=Path, help="use this pull instead of making a fresh one")
    ap.add_argument("--db", help="database to pull from, read only")
    ap.add_argument("--sound", dest="maps", metavar="MAPS", nargs="*", default=[])
    ap.add_argument("--dir", type=Path)
    a = ap.parse_args(argv)
    path = a.csv or pull(db=a.db)
    rows = load(path)
    if a.command == "power":
        r = power(rows)
        print(f"held-out years {r['heldOutYears']}, performances of {FLOOR // 60} minutes or longer")
        for t in r["table"]:
            print(f"  {t['picks']:4d} new picks (~{t['picks'] / r['overall']:.0f} months): "
                  f"sd of the difference {t['sd']:.4f}, power {t['power']:.2f}, "
                  f"if the true edge is half as big {t['powerIfHalf']:.2f}")
        print(f"mean edge {r['table'][-1]['meanDiff']:+.4f}; such picks per calendar month "
              f"{r['picksPerMonth']}, overall {r['overall']}")
    elif a.command == "current":
        out = EAR / "data" / "rank" / "current.csv"
        print(f"{current(rows, a.maps, out)} performances -> {out}")
    elif a.command == "freeze":
        out = a.dir or FREEZES / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        man = freeze(rows, a.maps, out, sha(path))
        print(f"froze {len(man['ranking'])} unpicked performances, "
              f"{len(man['alreadyPicked'])} already picked, audio in use: {man['audioInUse']}")
        if not man["gitClean"]:
            print("warning: ear/ has uncommitted changes, so the commit does not pin this code")
        print(f"{out / 'manifest.json'}\nsha256 {sha(out / 'manifest.json')}")
    else:
        if not a.dir:
            ap.error("confirm needs --dir")
        man = json.loads((a.dir / "manifest.json").read_text())
        print(f"manifest sha256 {sha(a.dir / 'manifest.json')} (compare with the one "
              f"printed at the freeze)")
        print(json.dumps(confirm(man, a.dir, rows, a.maps), indent=1))


if __name__ == "__main__":
    main()
