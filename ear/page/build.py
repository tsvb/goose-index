"""Write ear/data/page/: index.html plus versions.json. Publish that folder's two files.

Reads data/performances.csv, and when they exist data/rank/current.csv (unique_id,score)
and data/maps.jsonl. The page never says a map exists unless one does.
"""
import csv, json, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OUT = DATA / "page"


def secs(t):
    p = [int(x) for x in t.split(":")] if t and t.replace(":", "").isdigit() else None
    return sum(v * 60 ** i for i, v in enumerate(reversed(p))) if p else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rank = {}
    if (DATA / "rank" / "current.csv").exists():
        rank = {r["unique_id"]: float(r["score"]) for r in csv.DictReader(open(DATA / "rank" / "current.csv"))}
    maps = {}
    if (DATA / "maps.jsonl").exists():
        for line in open(DATA / "maps.jsonl"):
            m = json.loads(line)
            c = (m["jam"] or {}).get("confidence", 0)
            if m["uniqueId"] not in maps or c > maps[m["uniqueId"]][0]:
                maps[m["uniqueId"]] = (c, m)
    rows = []
    for p in csv.DictReader(open(DATA / "performances.csv")):
        s = secs(p["track_time"])
        if not s or s < 900 or p["show_date"] < "2021-01-01":
            continue
        r = {"id": p["unique_id"], "song": p["song"], "date": p["show_date"], "sec": s, "pick": int(p["is_jamchart"])}
        if p["unique_id"] in rank:
            r["score"] = round(rank[p["unique_id"]], 4)
        if p["unique_id"] in maps:
            m = maps[p["unique_id"]][1]
            r["map"] = {k: m[k] for k in ("durationSec", "energy", "jam", "changes", "versionsCompared")} | {
                "url": m["recording"]["url"], "file": m["recording"]["file"], "off": m["recording"]["songOffsetSec"]}
        rows.append(r)
    rows.sort(key=lambda r: (r["date"], r["id"]))
    (OUT / "versions.json").write_text("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n]\n")
    shutil.copy(HERE / "index.html", OUT / "index.html")
    print(len(rows), "versions,", sum(not r["pick"] for r in rows), "not on the jam chart,", sum("map" in r for r in rows), "with a map")


if __name__ == "__main__":
    main()
