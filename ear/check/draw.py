"""Build the eligible list (builder) and draw songs to mark from it (marker, in private).

    python -m check.draw eligible --maps <maps.jsonl> --songs data/performances.csv --out data/eligible.csv
    python -m check.draw draw --eligible eligible.csv --seed <secret> --out <outside the repo>/marks.csv

The eligible list holds every recording the engine was run on, including the ones where it
found no jam or withheld the start, and says nothing about what the engine found.
"""
from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

from .common import Refused, outside_repo, read_maps, run

COLS = ["uniqueId", "recordingId", "song", "date", "file", "url", "minutes"]
MARKS, RESERVES, MIN_MINUTES = 100, 50, 10
BANDS = [10, 15, 20]


def seen() -> set[str]:
    """Performances whose practice marks the builders may see. They can never be drawn."""
    with open(Path(__file__).with_name("practice.csv"), newline="", encoding="utf-8") as f:
        return {r["uniqueId"] for r in csv.DictReader(f)}


def eligible(maps, songs, leave_out=frozenset()) -> list[dict]:
    """One recording per performance: the longest, ties by ID, whatever the engine made of it."""
    best = {}
    for (uid, rec), m in sorted(maps.items()):
        if uid not in best or m["durationSec"] > best[uid]["durationSec"]:
            best[uid] = m
    out = []
    for uid, m in sorted(best.items()):
        minutes = m["durationSec"] / 60
        if minutes >= MIN_MINUTES and uid in songs and uid not in leave_out:
            r = m["recording"]
            out.append(dict(zip(COLS, [uid, r["id"], songs[uid]["song"], songs[uid]["show_date"],
                                       r.get("file", ""), r.get("url", ""), round(minutes, 1)])))
    return out


def draw(rows, seed: str, n=MARKS, reserves=RESERVES) -> list[dict]:
    """Length bands in proportion to the list; inside a band, songs take turns."""
    if len(rows) < n + reserves:
        raise Refused(f"the eligible list has fewer than {n + reserves} performances")
    rng = random.Random(seed)
    bands = defaultdict(lambda: defaultdict(list))
    for r in sorted(rows, key=lambda r: r["uniqueId"]):
        bands[sum(float(r["minutes"]) >= b for b in BANDS)][r["song"]].append(r)
    queues = {}
    for b, songs in sorted(bands.items()):
        names = sorted(songs)
        rng.shuffle(names)
        for s in names:
            rng.shuffle(songs[s])
        q = queues[b] = []
        while any(songs.values()):
            q += [songs[s].pop() for s in names if songs[s]]
    size = {b: len(q) for b, q in queues.items()}
    taken, out = dict.fromkeys(queues, 0), []
    for k in range(1, n + reserves + 1):       # always the band furthest behind its share
        b = max((b for b in queues if taken[b] < size[b]),
                key=lambda b: k * size[b] / len(rows) - taken[b])
        out.append(queues[b][taken[b]])
        taken[b] += 1
    main_, rest = out[:n], out[n:]
    rng.shuffle(main_)
    return main_ + rest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("eligible")
    e.add_argument("--maps", nargs="+", required=True)
    e.add_argument("--songs", required=True)
    e.add_argument("--out", type=Path, required=True)
    d = sub.add_parser("draw")
    d.add_argument("--eligible", required=True)
    d.add_argument("--seed", required=True)
    d.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "eligible":
        with open(a.songs, newline="", encoding="utf-8") as f:
            songs = {r["unique_id"]: r for r in csv.DictReader(f)}
        rows, cols, mode = eligible(read_maps(a.maps), songs, seen()), COLS, "w"
    else:
        outside_repo(a.out)
        if a.out.exists():
            raise Refused("that file exists already; a second draw would overwrite marks")
        with open(a.eligible, newline="", encoding="utf-8") as f:
            rows = draw(list(csv.DictReader(f)), a.seed)
        rows = [{"order": i + 1, "use": "mark" if i < MARKS else "reserve", **r, "startSec": ""}
                for i, r in enumerate(rows)]
        cols, mode = ["order", "use", *COLS, "startSec"], "x"
    with open(a.out, mode, newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows written")


if __name__ == "__main__":
    run(main)
