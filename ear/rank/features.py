"""What was knowable on the night, one row per performance.

Everything about a song's past, and everything about past picks, is read from shows on
strictly EARLIER DATES. Facts about the same night are limited to the setlist itself:
lengths, order, sets, segues. The pick label of the performance being scored, of the rest
of that night, and of anything later never enters its row (test_rank_features checks it).

One caveat no code can remove: the site stores picks without the date they were made. A pick
on an earlier show may have been added after the later show being scored. `label_delay_days`
withholds the picks of the most recent shows to measure how much that could matter.
"""
from __future__ import annotations

import bisect
import math
from collections import defaultdict
from datetime import timedelta

import numpy as np

NAMES = [
    "log_len", "len_vs_song", "song_med_log", "len_pct_song", "len_pct_year",
    "vs_show_longest", "rank_in_show", "set2plus", "encore", "segue_out", "arrow_out",
    "original", "song_pick_rate", "song_long_pick_rate",
]
# Longer is never scored lower, all else equal: the one thing already known to work.
RISING = {"log_len", "len_vs_song", "len_pct_song", "len_pct_year", "vs_show_longest"}
PRIOR = 8.0          # pseudo-performances pulling a song's pick rate to the overall rate
LONG = 600.0
nan = float("nan")


def build(rows: list[dict], label_delay_days: int = 0) -> np.ndarray:
    """Feature matrix aligned with `rows`. `rows` must hold the whole history."""
    X = np.full((len(rows), len(NAMES)), nan)
    by_date = defaultdict(list)
    for i, r in enumerate(rows):
        by_date[r["date"]].append(i)

    song_logs = defaultdict(list)
    timed_hist: list[tuple] = []                       # (date, length), in date order
    # pick history, fed from a queue so it can lag
    n_all = p_all = nl_all = pl_all = 0
    s_n, s_p = defaultdict(int), defaultdict(int)
    s_nl, s_pl = defaultdict(int), defaultdict(int)
    queue: list[tuple] = []
    qi = 0
    started = False                                    # editors had begun picking

    for d in sorted(by_date):
        # release labels from dates strictly before d (minus the delay)
        while qi < len(queue) and queue[qi][0] < d - timedelta(days=label_delay_days):
            idx = queue[qi][1]
            qi += 1
            started = started or any(rows[i]["pick"] for i in idx)
            if not started:
                continue
            for i in idx:
                r = rows[i]
                if math.isnan(r["sec"]):
                    continue
                s, y = r["song_id"], r["pick"]
                n_all += 1; p_all += y; s_n[s] += 1; s_p[s] += y
                if r["sec"] >= LONG:
                    nl_all += 1; pl_all += y; s_nl[s] += 1; s_pl[s] += y
        base = (p_all + 1) / (n_all + 10)
        base_l = (pl_all + 1) / (nl_all + 5)
        lo = bisect.bisect_left(timed_hist, (d - timedelta(days=365), 0.0))
        year_len = sorted(x for _, x in timed_hist[lo:])

        shows = defaultdict(list)
        for i in by_date[d]:
            shows[(rows[i]["order"], rows[i]["show"])].append(i)
        for idx in shows.values():
            lens = [rows[i]["sec"] for i in idx if not math.isnan(rows[i]["sec"])]
            longest = max(lens, default=nan)
            for i in idx:
                r = rows[i]
                s, L = r["song_id"], r["sec"]
                has = not math.isnan(L)
                lg = math.log(L) if has else nan
                h = song_logs[s]
                med = float(np.median(h)) if h else nan
                f = dict(
                    log_len=lg, song_med_log=med, len_vs_song=lg - med,
                    len_pct_song=float(np.mean(np.array(h) < lg)) if h and has else nan,
                    len_pct_year=(bisect.bisect_left(year_len, L) / len(year_len)
                                  if year_len and has else nan),
                    vs_show_longest=lg - math.log(longest) if has else nan,
                    rank_in_show=1 + sum(x > L for x in lens) if has else nan,
                    set2plus=int(r["set"] in ("2", "3", "4", "5")),
                    encore=int(str(r["set"]).startswith("e")),
                    segue_out=int(r["trans"] in (2, 3)), arrow_out=int(r["trans"] == 3),
                    original=r["original"],
                    song_pick_rate=(s_p[s] + PRIOR * base) / (s_n[s] + PRIOR),
                    song_long_pick_rate=(s_pl[s] + PRIOR * base_l) / (s_nl[s] + PRIOR),
                )
                X[i] = [f[n] for n in NAMES]
        # only now does tonight become the past
        for i in by_date[d]:
            r = rows[i]
            if not math.isnan(r["sec"]):
                song_logs[r["song_id"]].append(math.log(r["sec"]))
                bisect.insort(timed_hist, (d, r["sec"]))
        queue.append((d, by_date[d]))
    return X
