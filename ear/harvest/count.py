"""How much permitted tape there is, from the saved inventory and matches."""
import collections
import re

from . import eligibility, inventory, match, setlists, titles
from .util import read_json, write_json

LONG_SEC = 900
SINCE = "2021-01-01"


def source_key(rec):
    """Same date, taper and source text = one recording uploaded twice (16/24-bit, reseeds)."""
    taper, src = titles.key(rec["taper"]), re.sub(r"(16|24)\s*-?\s*bit|(44|48|88|96|192)(\.\d)?\s*k?hz", "", rec["source"].lower())
    if not taper and not src.strip():
        return rec["identifier"]
    return f"{rec['date'][:10]}|{taper}|{titles.key(src)[:200]}"


def match_all(s, log=print):
    data = setlists.load(s, log)
    catalog = titles.Catalog(data["songs"])
    by_date = match.index_shows(data)
    overrides = eligibility.load_overrides(s)
    items = []
    for rec in inventory.load_records(s):
        m = match.match_item(rec, by_date, catalog)
        m.update(eligibility.decide(rec, overrides))
        m.update(source_key=source_key(rec), taper=rec["taper"][:200], source=rec["source"][:500], hosts=rec["hosts"])
        items.append(m)
    write_json(s.harvest_dir / "matches.json", items)
    return items


def load_matches(s):
    items = read_json(s.harvest_dir / "matches.json")
    if items is None:
        raise SystemExit("no matches yet: run `python -m harvest.cli match` first")
    return items


def targets(data):
    """The two groups the project is judged on, as sets of unique ids."""
    long_unpicked, picks = set(), set()
    for sh in data["shows"]:
        for p in sh["performances"]:
            if p["sec"] and p["is_jamchart"]:
                picks.add(p["unique_id"])
            if p["sec"] and p["sec"] >= LONG_SEC and sh["date"] >= SINCE and not p["is_jamchart"]:
                long_unpicked.add(p["unique_id"])
    return long_unpicked, picks


def coverage(items, verdict):
    """unique_id -> {source_key: best shape} over usable ties in items with this verdict."""
    rank = {"single": 0, "split": 1, "combined": 2}
    cov = collections.defaultdict(dict)
    for it in items:
        if it["verdict"] != verdict:
            continue
        for t in it["tracks"]:
            if t["usable"]:
                for u in t["unique_ids"]:
                    old = cov[u].get(it["source_key"])
                    if old is None or rank[t["shape"]] < rank[old]:
                        cov[u][it["source_key"]] = t["shape"]
    return cov


def report(s, log=print):
    data = setlists.load(s, log)
    items = load_matches(s)
    perf = {p["unique_id"]: (p, sh) for sh in data["shows"] for p in sh["performances"]}
    long_unpicked, picks = targets(data)
    out = {"items": len(items),
           "verdicts": dict(collections.Counter(i["verdict"] for i in items)),
           "kinds": {v: dict(collections.Counter(i["kind"] for i in items if i["verdict"] == v))
                     for v in ("eligible", "review", "excluded")},
           "unmatched_eligible": sorted(((i["identifier"], i["why"]) for i in items
                                         if i["verdict"] == "eligible" and i["status"] != "matched")),
           "target_sizes": {"long_unpicked": len(long_unpicked), "timed_picks": len(picks)}}
    for verdict in ("eligible", "review"):
        cov = {u: v for u, v in coverage(items, verdict).items() if u in perf}
        if verdict == "review":  # what a person's reading could add
            have = coverage(items, "eligible")
            cov = {u: v for u, v in cov.items() if u not in have}
        alone = {u for u, v in cov.items() if any(x != "combined" for x in v.values())}
        songs = collections.Counter(perf[u][0]["song"] for u in cov)
        out[verdict] = {
            "performances": len(cov), "in_their_own_file": len(alone),
            "recordings": sum(len(v) for v in cov.values()),
            "untimed_performances": sum(1 for u in cov if not perf[u][0]["sec"]),
            "hours_of_timed_performances": round(sum(perf[u][0]["sec"] or 0 for u in cov) / 3600, 1),
            "long_unpicked": len(long_unpicked & cov.keys()), "timed_picks": len(picks & cov.keys()),
            "songs": len(songs),
            "songs_with_at_least": {str(n): sum(1 for c in songs.values() if c >= n) for n in (1, 2, 3, 5, 10, 20, 50, 100)},
            "by_year": dict(sorted(collections.Counter(perf[u][1]["date"][:4] for u in cov).items())),
            "per_song": dict(songs.most_common()),
        }
    write_json(s.harvest_dir / "count.json", out)
    e, r = out["eligible"], out["review"]
    log(f"items: {out['items']}  {out['verdicts']}")
    log(f"kinds: {out['kinds']}")
    log(f"permitted and matched: {e['performances']} performances ({e['in_their_own_file']} in a file of their own), "
        f"{e['recordings']} recordings, {e['hours_of_timed_performances']} h by setlist times "
        f"({e['untimed_performances']} performances have no time)")
    log(f"  {out['target_sizes']['long_unpicked']} long versions the chart leaves out: {e['long_unpicked']} have a tape")
    log(f"  {out['target_sizes']['timed_picks']} timed jam chart picks: {e['timed_picks']} have a tape")
    log("  songs with at least N taped versions: " + ", ".join(f"{k}: {v}" for k, v in e["songs_with_at_least"].items()))
    log(f"awaiting a person's reading (review): {r['performances']} more performances, "
        f"{r['long_unpicked']} more long, {r['timed_picks']} more picks")
    log(f"eligible items that matched no show: {len(out['unmatched_eligible'])}")
    log("versions per song (first 40): " + ", ".join(f"{k} {v}" for k, v in list(e["per_song"].items())[:40]))
    log(f"full report: {s.harvest_dir / 'count.json'}")
    return out
