"""Tie a tape to a show, and its files to performances.

Files and setlist are both ordered, so the tie is an alignment: a path through the grid of
files x performances. One step may join one file to one song, one file to several songs, or
several files to one song; files and songs may also be skipped. The best path wins, and
each join's confidence falls when another path that ties the file elsewhere scores nearly
as well. A wrong tie costs more than a missing one, so every doubtful case stays unusable.
"""
import datetime
import re

from . import titles
from .titles import ALIAS, EXACT, Resolved
from .util import printable

USABLE = 0.8       # ties below this are recorded, never used
MAX_JOIN = 6       # songs in one file
MAX_SPLIT = 4      # files holding one song
SKIP_SONG, SKIP_NAMED, SKIP_UNKNOWN = -1.0, -3.0, -0.5


def fit(length, want, n=1):
    """How well a file's length agrees with the setlist's time: 'good', 'near', 'bad' or None.

    A taper's file usually also holds some crowd, so it may run longer more than shorter.
    """
    if not length or not want:
        return None
    d = length - want
    if -12 - 6 * (n - 1) <= d <= 60 + 10 * (n - 1):
        return "good"
    if -max(40, 0.06 * want) <= d <= max(150, 0.12 * want):
        return "near"
    return "bad"


FIT_SCORE = {"good": 3.0, "near": 0.5, "bad": -5.0, None: 0.0}


def edges(files, perfs):
    """Every allowed join: (i0, i1, j0, j1, score, info)."""
    out = []
    n, m = len(files), len(perfs)
    for i, f in enumerate(files):
        r = f["resolved"]
        if r.status == "songs":
            for q, seq in r.readings:
                k = len(seq)
                for j in range(m - k + 1):
                    if not all(perfs[j + x]["song_id"] in seq[x] for x in range(k)):
                        continue
                    group = perfs[j:j + k]
                    want = sum(p["sec"] for p in group) if all(p["sec"] for p in group) else None
                    ft = fit(f["length"], want, k)
                    out.append((i, i + 1, j, j + k, 10 * q * k + FIT_SCORE[ft],
                                {"how": "title", "quality": q, "fit": ft}))
                    if k > 1 and fit(f["length"], group[0]["sec"]) == "good" and ft == "bad":
                        # "A > B" on a file as long as A alone: a segue note, B is the next file.
                        out.append((i, i + 1, j, j + 1, 8.0, {"how": "segue note", "quality": q, "fit": "good"}))
                    if k == 1:
                        # Titled for its first song only, but as long as that song and the next.
                        for k2 in (2, 3):
                            g2 = perfs[j:j + k2]
                            if len(g2) == k2 and ft == "bad" and all(p["sec"] for p in g2) and \
                                    fit(f["length"], sum(p["sec"] for p in g2), k2) == "good":
                                out.append((i, i + 1, j, j + k2, 9.0, {"how": "length only", "quality": q, "fit": "good"}))
        elif r.status == "unknown":
            for j, p in enumerate(perfs):
                ft = fit(f["length"], p["sec"])
                if ft == "good":
                    closeness = 1 - abs(f["length"] - p["sec"] - 12) / 60
                    out.append((i, i + 1, j, j + 1, 1.0 + closeness, {"how": "order", "quality": 0, "fit": ft}))
        # one song over several files, each titled with it
        for k in range(2, MAX_SPLIT + 1):
            group = files[i:i + k]
            if len(group) < k or any(g["resolved"].status != "songs" for g in group):
                break
            singles = [[(q, s[0]) for q, s in g["resolved"].readings if len(s) == 1] for g in group]
            if not all(singles):
                break
            for j, p in enumerate(perfs):
                qs = [max((q for q, s in ss if p["song_id"] in s), default=0) for ss in singles]
                if not all(qs) or not p["sec"] or not all(g["length"] for g in group):
                    continue
                ft = fit(sum(g["length"] for g in group), p["sec"], k)
                if ft == "good":
                    out.append((i, i + k, j, j + 1, 10 * min(qs) + 4 + k, {"how": "split", "quality": min(qs), "fit": ft}))
    return out


def align(files, perfs):
    """Best path and, for each join on it, its margin over the best path that disagrees."""
    n, m = len(files), len(perfs)
    skip = {"songs": SKIP_NAMED, "conflict": SKIP_NAMED, "unknown": SKIP_UNKNOWN, "filler": 0.0}
    skip_file = [skip[f["resolved"].status] for f in files]
    es = [e for e in edges(files, perfs) if e[3] - e[2] <= MAX_JOIN]
    starts, ends = {}, {}
    for e in es:
        starts.setdefault((e[0], e[2]), []).append(e)
        ends.setdefault((e[1], e[3]), []).append(e)
    F = [[0.0] * (m + 1) for _ in range(n + 1)]
    how = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == j == 0:
                continue
            best, w = float("-inf"), None
            if j:
                best, w = F[i][j - 1] + SKIP_SONG, ("song",)
            if i and F[i - 1][j] + skip_file[i - 1] > best:
                best, w = F[i - 1][j] + skip_file[i - 1], ("file",)
            for e in ends.get((i, j), ()):
                if F[e[0]][e[2]] + e[4] > best:
                    best, w = F[e[0]][e[2]] + e[4], e
            F[i][j], how[i][j] = best, w
    B = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            best = float("-inf")
            if j < m:
                best = B[i][j + 1] + SKIP_SONG
            if i < n:
                best = max(best, B[i + 1][j] + skip_file[i])
            for e in starts.get((i, j), ()):
                best = max(best, B[e[1]][e[3]] + e[4])
            B[i][j] = best
    total, path = F[n][m], []
    i, j = n, m
    while i or j:
        w = how[i][j]
        if w == ("song",):
            j -= 1
        elif w == ("file",):
            i -= 1
        else:
            path.append(w)
            i, j = w[0], w[2]
    path.reverse()
    through = [(F[e[0]][e[2]] + e[4] + B[e[1]][e[3]], e) for e in es]
    # The rival set: any other join touching one of this join's files or songs.
    margins = []
    for p in path:
        rival = float("-inf")
        for t, e in through:
            if e is p or (e[0], e[1], e[2], e[3]) == (p[0], p[1], p[2], p[3]):
                continue
            if (e[0] < p[1] and p[0] < e[1]) or (e[2] < p[3] and p[2] < e[3]):
                rival = max(rival, t)
        margins.append(total - rival)
    return total, list(zip(path, margins))


def confidence(e, margin):
    info, k = e[5], e[3] - e[2]
    how, q, ft = info["how"], info["quality"], info["fit"]
    if how == "title":
        c = {"good": 0.98, "near": 0.85, None: 0.88, "bad": 0.4}[ft] * (q if q else 1)
        if k > 1:
            c -= 0.03
        need = 2.0
    elif how == "split":
        c, need = 0.9 * q, 2.0
    elif how == "segue note":
        c, need = 0.82, 2.0
    elif how == "length only":
        c, need = 0.6, 2.0
    else:
        c, need = 0.5, 1.0   # lifted only by order_support()
    if margin < need:
        c = min(c, 0.45 + 0.1 * max(0.0, margin / need))
    return round(c, 3)


def order_support(path, files, perfs):
    """Untitled files may be used when the lengths alone pin the order down.

    Either the file sits in a gap of exactly one song between two title ties, or the whole
    tape is untitled and nearly every file and timed song agree in length, in order.
    """
    joined = [e for e, _ in path]
    order = [e for e in joined if e[5]["how"] == "order"]
    live = [f for f in files if f["resolved"].status != "filler"]
    whole = (len(order) >= 8 and len(order) >= 0.85 * len(live) and len(order) >= 0.85 * len(perfs)
             and all(abs(files[e[0]]["length"] - perfs[e[2]]["sec"]) <= 45 for e in order))
    out = {}
    for x, (e, margin) in enumerate(path):
        if e[5]["how"] != "order" or margin < 1.0:
            continue
        before = joined[x - 1] if x else None
        after = joined[x + 1] if x + 1 < len(joined) else None
        gap = (before and after and before[5]["how"] == after[5]["how"] == "title"
               and before[3] == e[2] and after[2] == e[3]
               and all(files[i]["resolved"].status == "filler" for i in [*range(before[1], e[0]), *range(e[1], after[0])]))
        if gap or whole:
            out[x] = 0.82
    return out


# ---- the show ----

def item_dates(rec):
    """Dates the item gives for itself, by field."""
    out = {}
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", rec["date"])
    if m:
        out["date"] = m[0]
    for field in ("identifier", "title"):
        s = rec[field]
        m = re.search(r"(?<!\d)(20[12]\d)[-._/ ]?(\d\d)[-._/ ]?(\d\d)(?!\d)", s)
        if m:
            out[field] = f"{m[1]}-{m[2]}-{m[3]}"
            continue
        m = re.search(r"(?<!\d)([12]\d)-(\d\d)-(\d\d)(?!\d)", s) if field == "identifier" else \
            re.search(r"(?<!\d)(\d{1,2})[-./](\d{1,2})[-./](?:20)?([12]\d)(?!\d)", s)
        if m:
            y, mo, d = (m[1], m[2], m[3]) if field == "identifier" else (m[3], m[1], m[2])
            out[field] = f"20{y}-{int(mo):02d}-{int(d):02d}"
    def real(v):
        try:
            datetime.date.fromisoformat(v)
            return True
        except ValueError:
            return False
    return {k: v for k, v in out.items() if real(v)}


GENERIC = {"the", "at", "of", "and", "music", "hall", "theatre", "theater", "center", "centre", "festival",
           "park", "live", "arena", "amphitheatre", "amphitheater", "club", "goose", "new"}


def venue_score(rec, show):
    a = {w for w in titles.words(" ".join([rec["venue"], rec["coverage"], rec["title"]])) if len(w) > 2} - GENERIC
    v = {w for w in titles.words(show["venue"] or "") if len(w) > 2} - GENERIC
    c = {w for w in titles.words(show["city"] or "") if len(w) > 2} - GENERIC
    return 2 * len(a & v) / max(1, len(v)) + (1 if c and c <= a else 0)


EARLY = re.compile(r"\bearly\b|\bmatinee\b|\bafternoon\b|\bshow ?(?:1|one)\b|\b1st show\b|\bfirst show\b", re.I)
LATE = re.compile(r"\blate\b|\blate[ -]?night\b|\bevening\b|\bshow ?(?:2|two)\b|\b2nd show\b|\bsecond show\b", re.I)


def tie_to_show(rec, show_perfs, catalog, file_titles):
    ids = {p["song_id"] for p in show_perfs}
    files = [{"name": t["name"], "length": t["length"], "title": ti,
              "resolved": catalog.resolve(ti, ids) if ti else Resolved("unknown")}
             for t, ti in zip(rec["tracks"], file_titles)]
    total, path = align(files, show_perfs)
    return files, total, path


def usable_titles(rec):
    """One title per file, and where it came from."""
    n = len(rec["tracks"])
    tags = [t["title"] for t in rec["tracks"]]
    # A tag that is only the file name or the show's name says nothing.
    tags = ["" if re.search(r"(?i)\.(?:flac|shn|mp3)$|goose\d{2,4}-|^goose\b.*20\d\d", t) or len(t) > 300 else t for t in tags]
    if len(set(tags)) <= max(1, n // 3):
        tags = [""] * n
    names = [titles.title_from_name(t["name"]) for t in rec["tracks"]]
    desc = titles.from_description(rec["description"], rec["tracks"]) or [""] * n
    out = [next(((src, t) for src, t in (("tag", a), ("filename", b), ("description", c)) if titles.key(titles.clean(t))),
                ("none", "")) for a, b, c in zip(tags, names, desc)]
    return [t for _, t in out], [s for s, _ in out]


def match_item(rec, shows_by_date, catalog):
    """{show_ids, status, why, tracks: [...]} for one inventory record."""
    res = {"identifier": rec["identifier"], "show_ids": [], "status": "unmatched", "why": "", "tracks": []}
    dates = item_dates(rec)
    if not dates:
        return {**res, "why": "no usable date"}
    if len(set(dates.values())) > 1:
        return {**res, "why": f"its dates disagree: {dates}"}
    date = next(iter(dates.values()))
    res["date"] = date
    shows = [s for s in shows_by_date.get(date, []) if s["performances"]]
    if not shows:
        return {**res, "why": f"no setlist for {date}"}
    if not rec["tracks"]:
        return {**res, "why": "no tracks"}
    file_titles, sources = usable_titles(rec)

    options = [([s], s["performances"]) for s in shows]
    if len(shows) > 1:
        options.append((shows, [p for s in shows for p in s["performances"]]))
    tried = []
    for group, perfs in options:
        files, total, path = tie_to_show(rec, perfs, catalog, file_titles)
        strong = [(e, m) for e, m in path if e[5]["how"] != "order" and e[5]["fit"] != "bad"]
        skipped = len(perfs) - sum(e[3] - e[2] for e, _ in path)
        score = total - SKIP_SONG * skipped  # songs missing from the tape are not evidence against a show
        if len(group) == 1:
            score += 2 * venue_score(rec, group[0])
            hint = f"{rec['identifier']} {rec['title']} {rec['coverage']} {rec['venue']}".replace("_", " ")
            if len(shows) == 2 and shows[0]["show_order"] != shows[1]["show_order"]:
                first = group[0]["show_order"] == min(s["show_order"] or 0 for s in shows)
                if bool(EARLY.search(hint)) != bool(LATE.search(hint)):
                    score += 3 if bool(EARLY.search(hint)) == first else -3
        elif not all(any(perfs[e[2]] in s["performances"] for e, _ in strong) for s in group):
            continue
        else:
            score -= 3
        tried.append((score, group, perfs, files, path))
    tried.sort(key=lambda t: -t[0])
    score, group, perfs, files, path = tried[0]
    lift = order_support(path, files, perfs)

    named = [f for f in files if f["resolved"].status in ("songs", "conflict")]
    title_files = sum(e[1] - e[0] for e, _ in path if e[5]["how"] != "order" and e[5]["fit"] != "bad")
    if len(shows) > 1 and len(tried) > 1:
        rival = max((t[0] for t in tried[1:] if len(t[1]) == 1 and t[1] != group), default=float("-inf"))
        if len(group) == 1 and score - rival < 6:
            return {**res, "why": f"{len(shows)} shows that day and the tape does not say which"}
    if named and (title_files < 0.6 * len(named) or (len(named) >= 4 and title_files < 2)):
        return {**res, "why": f"only {title_files} of {len(named)} titled files agree with the setlist"}
    if not named and not lift:
        return {**res, "why": "no titles, and the lengths do not settle the order"}

    res["show_ids"] = [s["show_id"] for s in group]
    tied_songs = {j for e, _ in path for j in range(e[2], e[3])}
    for x, (e, margin) in enumerate(path):
        c = lift.get(x, confidence(e, margin))
        n_files, n_songs = e[1] - e[0], e[3] - e[2]
        if e[5]["how"] == "title" and e[5]["fit"] is None and e[3] < len(perfs) and e[3] not in tied_songs:
            c = min(c, 0.7)  # no length to go by, and the next song has no file: it may be inside this one
        res["tracks"].append({
            "files": [files[i]["name"] for i in range(e[0], e[1])],
            "lengths": [files[i]["length"] for i in range(e[0], e[1])],
            "titles": [printable(files[i]["title"], 120) for i in range(e[0], e[1])],
            "title_from": sources[e[0]],
            "unique_ids": [p["unique_id"] for p in perfs[e[2]:e[3]]],
            "songs": [p["song"] for p in perfs[e[2]:e[3]]],
            "shape": "combined" if n_songs > 1 else "split" if n_files > 1 else "single",
            "how": e[5]["how"], "length_fit": e[5]["fit"], "margin": round(min(margin, 99.0), 2),
            "confidence": c, "usable": c >= USABLE,
        })
    used = {i for e, _ in path for i in range(e[0], e[1])}
    res["loose_files"] = [{"file": f["name"], "title": printable(f["title"], 120), "read_as": f["resolved"].status}
                          for i, f in enumerate(files) if i not in used]
    n = sum(t["usable"] for t in res["tracks"])
    res["status"] = "matched" if n else "unmatched"
    res["why"] = f"{n} usable ties from {len(files)} files and {len(perfs)} songs"
    return res


def index_shows(data):
    by_date = {}
    for s in data["shows"]:
        by_date.setdefault(s["date"], []).append(s)
    for v in by_date.values():
        v.sort(key=lambda s: (s["show_order"] or 0, s["show_id"]))
    return by_date
