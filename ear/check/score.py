"""Score jam starts against private marks. Prints totals only.

    python -m check.score --marks <private.csv> --maps <maps.jsonl> [--conversions <file.csv>]

Run from ear/, by the checker, never by a builder. See PROTOCOL.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from statistics import median

from .common import FLOOR, WITHIN, Refused, read_maps, read_marks, run, wilson

MIN_MARKS = 20


def read_conversions(path) -> dict:
    """uniqueId,fromRecordingId,toRecordingId,rate,shiftSec:
    file time on `to` = rate * file time on `from` + shiftSec."""
    out = {}
    if path:
        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                for r in csv.DictReader(f):
                    v = float(r["rate"]), float(r["shiftSec"])
                    if not all(map(math.isfinite, v)):
                        raise ValueError
                    out.setdefault((r["uniqueId"], r["fromRecordingId"]), {})[
                        r["toRecordingId"]] = v
        except (OSError, KeyError, ValueError, TypeError):
            raise Refused("the conversions file could not be read") from None
    return out


def _confidence(m) -> float:
    return (m.get("jam") or {}).get("confidence") or 0.0


def score(marks, maps, conversions=None) -> dict:
    if len(marks) < MIN_MARKS:
        raise Refused(f"fewer than {MIN_MARKS} marks; totals that small could give a mark away")
    conversions = conversions or {}
    n, unmatched, withheld, errors = len(marks), 0, 0, []
    for uid, (rec, sec) in marks.items():
        m = maps.get((uid, rec))
        if m is None:
            ways = [(maps[(uid, to)], v) for to, v in conversions.get((uid, rec), {}).items()
                    if (uid, to) in maps]
            if not ways:
                unmatched += 1
                continue
            m, (rate, shift) = max(ways, key=lambda w: (_confidence(w[0]), w[0]["durationSec"]))
            sec = rate * sec + shift
        if _confidence(m) < FLOOR:
            withheld += 1
            continue
        # the mark is on the file's clock, the map on the song's
        errors.append(m["jam"]["startSec"] - (sec - m["recording"]["songOffsetSec"]))
    hits = sum(abs(e) <= WITHIN + 1e-9 for e in errors)
    lo, hi = wilson(hits, n)
    out = {"marks": n, "shareWithin15s": round(hits / n, 3),
           "wilson95": [round(lo, 3), round(hi, 3)], "meets80Percent": hits / n >= 0.8,
           "coverage": round(len(errors) / n, 3),
           "unmatchedCountedAsMisses": unmatched, "withheldCountedAsMisses": withheld}
    # a median over a handful of starts would be close to showing one of them
    out["medianAbsErrorSecWhereShown"] = (round(median(map(abs, errors)), 1)
                                          if len(errors) >= MIN_MARKS else None)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--marks", required=True)
    ap.add_argument("--maps", required=True, nargs="+")
    ap.add_argument("--conversions")
    a = ap.parse_args(argv)
    marks, blank = read_marks(a.marks)
    out = score(marks, read_maps(a.maps), read_conversions(a.conversions))
    print(json.dumps({**out, "leftBlankNoJamHeard": blank}, indent=1))


if __name__ == "__main__":
    run(main)
