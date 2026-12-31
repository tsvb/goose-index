"""Hold back the starts that singing contradicts (docs/ear/SINGING.md).

  python -m voice.apply IN.jsonl OUT.jsonl

A contradicted start keeps its place in the file, and its confidence is halved, to 0.49 at
most, which is under the 0.5 floor. Nothing else about a map changes, and no confidence ever goes up.
voice/verdicts.json holds the verdicts and names the versions tested. Run it after each remap."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
MARK = "+singing"


def held(m: dict, song: str, verdicts: dict) -> bool:
    return m["jam"] is not None and (song in verdicts["songs"] or m["uniqueId"] in verdicts["versions"])


def apply(m: dict, song: str, verdicts: dict) -> dict:
    if m["engine"].endswith(MARK):
        raise SystemExit("These maps have already been through the singing check.")
    out = {**m, "engine": m["engine"] + MARK}
    if held(m, song, verdicts):
        out["jam"] = {**m["jam"], "confidence": min(0.49, round(m["jam"]["confidence"] / 2, 3))}
    return out


def main(src: str, dst: str) -> None:
    verdicts = json.loads((HERE / "verdicts.json").read_text())
    song = {r["unique_id"]: r["song"] for r in csv.DictReader(open(HERE.parent / "data/performances.csv"))}
    lines = [apply(m, song[m["uniqueId"]], verdicts) for m in map(json.loads, open(src))]
    before = sum(1 for l in open(src) if ((json.loads(l)["jam"] or {}).get("confidence") or 0) >= 0.5)
    after = sum(1 for m in lines if ((m["jam"] or {}).get("confidence") or 0) >= 0.5)
    with open(dst, "x") as f:
        f.writelines(json.dumps(m, separators=(",", ":")) + "\n" for m in lines)
    print(f"{len(lines)} maps, starts shown {before} -> {after}")


if __name__ == "__main__":
    main(*sys.argv[1:])
