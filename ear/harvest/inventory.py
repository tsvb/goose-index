"""Page through the collection, save each item's metadata, and read it back as records."""
import json
import re
import urllib.parse

from .httpc import GaveUp, HttpError
from .util import (as_list, parse_int, parse_length, plain, read_json, text, valid_identifier,
                   write_atomic, write_json)

FIELDS = ["identifier", "title", "date", "creator", "mediatype", "publicdate",
          "oai_updatedate", "item_size", "source", "venue", "coverage"]
PAGE = 1000

LOSSLESS = {"flac", "24bit flac", "shorten", "apple lossless audio", "wave", "aiff"}
LOSSY = {"vbr mp3", "ogg vorbis", "mp3", "128kbps mp3", "256kbps mp3", "320kbps mp3",
         "160kbps mp3", "192kbps mp3", "64kbps mp3", "128kbps m3u-mp3", "mpeg-4 audio", "opus"}


class BadShape(Exception):
    """archive.org answered with something the documented format does not describe."""


def _json(client, url):
    body = client.get(url)
    try:
        return json.loads(body)
    except ValueError:
        raise BadShape(f"not JSON: {url}: {body[:200]!r}") from None


def scrape(client, s):
    """services/search/v1/scrape: cursor paging, no depth limit. Yields item dicts."""
    cursor, seen, total = None, 0, None
    while True:
        q = {"q": f"collection:{s.collection}", "fields": ",".join(FIELDS), "count": PAGE}
        if cursor:
            q["cursor"] = cursor
        d = _json(client, f"{s.api_base}/services/search/v1/scrape?{urllib.parse.urlencode(q)}")
        if not isinstance(d, dict) or not isinstance(d.get("items"), list):
            raise BadShape(f"scrape: no items list; keys {sorted(d)[:8] if isinstance(d, dict) else type(d)}")
        total = d.get("total", total)
        seen += len(d["items"])
        yield from d["items"]
        new = d.get("cursor")
        if not new:
            break
        if new == cursor or not d["items"]:
            raise BadShape("scrape: the cursor did not advance")
        cursor = new
    if isinstance(total, int) and seen < total:
        raise BadShape(f"scrape: got {seen} of {total} items")


def advancedsearch(client, s):
    """advancedsearch.php: page/rows paging, the fallback. Refuses to go past 10,000 rows."""
    page, seen = 1, 0
    while True:
        q = [("q", f"collection:{s.collection}"), ("rows", PAGE), ("page", page),
             ("output", "json"), ("sort[]", "identifier asc")] + [("fl[]", f) for f in FIELDS]
        d = _json(client, f"{s.api_base}/advancedsearch.php?{urllib.parse.urlencode(q)}")
        r = d.get("response") if isinstance(d, dict) else None
        if not isinstance(r, dict) or not isinstance(r.get("docs"), list) or not isinstance(r.get("numFound"), int):
            raise BadShape("advancedsearch: no response.docs / response.numFound")
        seen += len(r["docs"])
        yield from r["docs"]
        if seen >= r["numFound"]:
            return
        if not r["docs"] or seen >= 10000:
            raise BadShape(f"advancedsearch: got {seen} of {r['numFound']} items")
        page += 1


def run(client, s, refresh=False, limit=None, log=print):
    """Search, save the notice, then save metadata for each item not already on disk."""
    save_notice(client, s, log)
    try:
        items = list(scrape(client, s))
    except (BadShape, HttpError) as e:
        log(f"scrape API unusable ({e}); trying advancedsearch")
        items = list(advancedsearch(client, s))
    by_id = {}
    for it in items:
        ident = it.get("identifier") if isinstance(it, dict) else None
        if valid_identifier(ident):
            by_id[ident] = it
        else:
            log(f"skipped an item with an unusable identifier: {ident!r:.100}")
    write_json(s.harvest_dir / "search.json", by_id)
    todo = [i for i in sorted(by_id) if refresh or stale(s, i, by_id[i])]
    log(f"{len(by_id)} items in the collection, {len(todo)} to read")
    failed = {}
    for n, ident in enumerate(todo[:limit], 1):
        try:
            d = fetch_metadata(client, s, ident)
        except (HttpError, BadShape, GaveUp) as e:
            if isinstance(e, GaveUp) and len(failed) >= 5:
                raise
            failed[ident] = str(e)
            continue
        d["_search_updated"] = text(by_id[ident].get("oai_updatedate"))
        write_json(s.items_dir / f"{ident}.json", d)
        if n % 50 == 0:
            log(f"  {n}/{len(todo)}")
    write_json(s.harvest_dir / "inventory_failed.json", failed)
    return {"items": len(by_id), "read": len(todo[:limit]) - len(failed), "failed": failed}


def stale(s, ident, hit):
    d = read_json(s.items_dir / f"{ident}.json")
    return d is None or d.get("_search_updated", "") != text(hit.get("oai_updatedate"))


def fetch_metadata(client, s, ident):
    d = _json(client, f"{s.api_base}/metadata/{urllib.parse.quote(ident)}")
    if not isinstance(d, dict):
        raise BadShape(f"metadata for {ident} is not an object")
    if d and not d.get("is_dark") and not (isinstance(d.get("metadata"), dict) and isinstance(d.get("files"), list)):
        raise BadShape(f"metadata for {ident}: keys {sorted(d)[:12]}")
    return d  # {} is archive.org's answer for an item that does not exist


def save_notice(client, s, log=print):
    """The collection's own words, unedited, for a person to read before any download."""
    d = fetch_metadata(client, s, s.collection)
    write_json(s.harvest_dir / "collection_raw.json", d)
    md = d.get("metadata") or {}
    parts = [f"Saved verbatim from {s.api_base}/details/{s.collection}. Read this before fetching.\n"]
    for key in sorted(md):
        parts.append(f"===== {key} =====\n{text(md[key])}\n")
    path = s.harvest_dir / "COLLECTION_NOTICE.txt"
    write_atomic(path, "\n".join(parts))
    if not text(md.get("description")) and not text(md.get("rights")):
        log("warning: the collection has no description or rights text; check its page by hand")
    log(f"collection notice saved: {path}")


# ---- reading saved items back ----

def file_order(name):
    """Sort key: disc/set and track from the file name when it has them, else natural order."""
    path = name.lower()
    base = path.rsplit("/", 1)[-1]
    natural = [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", path)]
    natural = [(0, p, "") if isinstance(p, int) else (1, 0, p) for p in natural]
    m = re.search(r"(?:^|[^a-z])(?:cd|disc|disk|set|d|s)[ _-]?(\d{1,2})[ _.-]*(?:track|trk|t)[ _-]?(\d{1,3})(?!\d)", base)
    if m:
        return (0, int(m[1]), int(m[2]), natural)
    m = re.search(r"(?:^|[^a-z])(?:encore|enc|e)[ _-]?(\d?)[ _.-]*(?:track|trk|t)[ _-]?(\d{1,3})(?!\d)", base)
    if m:
        return (0, 90 + int(m[1] or 0), int(m[2]), natural)
    return (1, 0, 0, natural)


def tracks(item):
    """The recording's tracks in playing order, each with its usable files.

    One lossless set is chosen when an item carries several (16- and 24-bit, say).
    """
    files = [f for f in item.get("files") or [] if isinstance(f, dict) and text(f.get("name"))]
    def fmt(f):
        return text(f.get("format")).strip().lower()
    def entry(f):
        return {"name": text(f.get("name")), "format": text(f.get("format")),
                "size": parse_int(f.get("size")), "md5": text(f.get("md5")).lower() or None,
                "length": parse_length(f.get("length")),
                "private": text(f.get("private")).lower() == "true"}
    audio = [f for f in files if fmt(f) in LOSSLESS | LOSSY]
    originals = [f for f in audio if text(f.get("source")).lower() == "original"]
    groups = {}
    for f in originals:
        groups.setdefault(fmt(f), []).append(f)
    if not groups:
        return []
    order = ["flac", "24bit flac", "shorten"]
    best = max(groups, key=lambda g: (len(groups[g]), g in LOSSLESS, -order.index(g) if g in order else -9))
    chosen = groups[best]
    if all(file_order(text(f["name"]))[0] == 0 for f in chosen):
        chosen.sort(key=lambda f: file_order(text(f["name"])))
    else:
        chosen.sort(key=lambda f: file_order(text(f["name"]))[3])
    chosen = _drop_copied_folders(chosen)
    out = []
    for f in chosen:
        me = entry(f)
        derived = [entry(g) for g in audio
                   if text(g.get("source")).lower() == "derivative" and text(g.get("original")) == me["name"]]
        length = me["length"] or next((g["length"] for g in derived if g["length"]), None)
        out.append({"name": me["name"], "length": length,
                    "title": plain(f.get("title")).strip(), "files": [me] + derived})
    return out


def _drop_copied_folders(chosen):
    folders = {}
    for f in chosen:
        folders.setdefault(text(f["name"]).rpartition("/")[0], []).append(f)
    kept, seen = set(), set()
    for d, fs in folders.items():
        sig = tuple(round(parse_length(f.get("length")) or -1) for f in fs)
        if -1 in sig or sig not in seen:
            kept.add(d)
        seen.add(sig)
    return [f for f in chosen if text(f["name"]).rpartition("/")[0] in kept]


def record(ident, item):
    """The part of an item the later steps use."""
    md = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    r = {"identifier": ident, "dark": bool(item.get("is_dark")) or not md}
    for k in ("title", "creator", "date", "venue", "coverage", "source", "lineage", "taper",
              "transferer", "mediatype", "access-restricted-item"):
        r[k] = plain(md.get(k)).strip()
    r["notes"] = plain(md.get("notes"))
    r["description"] = plain(md.get("description"))
    r["subject"] = plain(md.get("subject"))
    r["collection"] = as_list(md.get("collection"))
    r["hosts"] = sorted({h for h in [text(item.get("server")), text(item.get("d1")), text(item.get("d2")),
                                     *as_list(item.get("workable_servers"))] if h})
    r["tracks"] = tracks(item)
    return r


def load_records(s):
    for path in sorted(s.items_dir.glob("*.json")):
        if valid_identifier(path.stem):
            yield record(path.stem, read_json(path))
