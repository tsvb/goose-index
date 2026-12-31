"""Run from ear/: python -m voice.score. Applies voice/rule.py to every measured recording, prints
how often it fires on moved starts beside it, and writes voice/verdicts.json for voice.apply."""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .detect import sung
from .rule import contradicts, flagged_songs, sung_soon

HERE = Path(__file__).parent
DATA = HERE.parent / "data"


def judge(sample, runs, shift=0.0):
    out = []
    for x in sample:
        start = x["startSec"] + x["off"] + shift
        end = (x["dur"] if x["returnSec"] is None else x["returnSec"]) + x["off"]
        if start >= x["off"] and end - start >= 60:
            out.append((x["song"], x["uid"], contradicts(runs[x["uid"]], start, end)))
    return out


def main():
    sample = [x for x in json.loads((DATA / "voice-sample.json").read_text()) if (DATA / f"voice/{x['uid']}.npz").exists()]
    runs = {x["uid"]: sung(np.load(DATA / f"voice/{x['uid']}.npz")) for x in sample}
    for shift in (0, -60, -30, 200, 300):
        v = judge(sample, runs, shift)
        songs = flagged_songs([(s, bad) for s, _, bad in v])
        print(f"start {shift:+d} s: versions {sum(b for *_, b in v)}/{len(v)}, songs {len(songs)}/{len({s for s, *_ in v})}")
        if shift == 0:
            tested = defaultdict(int)
            for s, *_ in v:
                tested[s] += 1
            thin = {x["uid"] for x in sample if x["confidence"] == 0.5 and x.get("partners", 99) <= 9
                    and sung_soon(runs[x["uid"]], x["startSec"] + x["off"])}
            print(f"also withheld, few versions and sung soon after: {len(thin - {u for _, u, b in v if b})}")
            (HERE / "verdicts.json").write_text(json.dumps({"songs": sorted(songs), "versions": sorted({u for _, u, b in v if b} | thin), "tested": dict(sorted(tested.items()))}, indent=1) + "\n")


if __name__ == "__main__":
    main()
