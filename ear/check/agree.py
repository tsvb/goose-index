"""How well the marker agrees with themselves on songs marked twice. Totals only.

    python -m check.agree --marks <private.csv> --again <private-second-pass.csv>
"""
from __future__ import annotations

import argparse
import json
from statistics import median

from .common import WITHIN, Refused, read_marks, run

MIN_PAIRS = 10


def agree(first, second) -> dict:
    d = [abs(first[u][1] - second[u][1]) for u in second
         if u in first and first[u][0] == second[u][0]]
    if len(d) < MIN_PAIRS:
        raise Refused(f"fewer than {MIN_PAIRS} songs marked twice on the same recording")
    return {"markedTwice": len(d), "shareWithin15s": round(sum(x <= WITHIN for x in d) / len(d), 3),
            "medianDifferenceSec": round(median(d), 1)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--marks", required=True)
    ap.add_argument("--again", required=True)
    a = ap.parse_args(argv)
    print(json.dumps(agree(read_marks(a.marks)[0], read_marks(a.again)[0]), indent=1))


if __name__ == "__main__":
    run(main)
