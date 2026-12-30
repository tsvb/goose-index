"""Read a taper's track title as songs from the setlist.

A title is resolved to "readings". A reading is a list of song-id sets, one per song the
title names, in order, plus how sure the reading is. A title that names a known song which
is not in the show's setlist resolves to a conflict, and is never forced onto another song.
"""
import difflib
import re
import unicodedata
from dataclasses import dataclass

EXACT, ALIAS, FUZZY = 1.0, 0.95, 0.88

# Short names tapers use -> elgoose.net song names. Several names = one title, several songs.
ALIASES = {
    "seekers": ["Seekers on the Ridge pt I", "Seekers on the Ridge pt II"],
    "seekers on the ridge": ["Seekers on the Ridge pt I", "Seekers on the Ridge pt II"],
    "seekers 1 & 2": ["Seekers on the Ridge pt I", "Seekers on the Ridge pt II"],
    "seekers i & ii": ["Seekers on the Ridge pt I", "Seekers on the Ridge pt II"],
    "seekers on the ridge pts 1 & 2": ["Seekers on the Ridge pt I", "Seekers on the Ridge pt II"],
    "seekers on the ridge i & ii": ["Seekers on the Ridge pt I", "Seekers on the Ridge pt II"],
    "seekers 1": ["Seekers on the Ridge pt I"],
    "seekers 2": ["Seekers on the Ridge pt II"],
    "seekers on the ridge 1": ["Seekers on the Ridge pt I"],
    "seekers on the ridge 2": ["Seekers on the Ridge pt II"],
    "madhu": ["Madhuvan"],
    "empress": ["The Empress Of Organos"],
    "wysteria": ["Wysteria Lane"],
    "wisteria": ["Wysteria Lane"],
    "eoar": ["Echo of a Rose"],
    "tnk": ["Tomorrow Never Knows"],
    "lovelight": ["Turn On Your Love Light"],
    "turn on your lovelight": ["Turn On Your Love Light"],
    "seven twenty six": ["726"],
    "7/26": ["726"],
    "7-26": ["726"],
    "crosseyed": ["Crosseyed & Painless"],
    "half step": ["Mississippi Half-Step Uptown Toodeloo"],
    "night rays": ["Turbulence & The Night Rays"],
    "lazy poet": ["Hot Love & The Lazy Poet"],
    "shenanigans": ["Same Old Shenanigans"],
    "pina colada song": ["Escape (The Piña Colada Song)"],
    "2001": ["Also Sprach Zarathustra"],
}

FILLER = re.compile(
    r"^(?:(?:pre|post)[ -]?show |band |stage |crowd |set |encore |the |opening |closing |final |rick |peter |trevor |ben |jeff |cotter )*"
    r"(?:tunings?|tune ?up|banter|crowd(?: noise)?|audience|applause|cheers|cheering|chatter|talk(?:ing)?|"
    r"intros?|introductions?|outros?|announcements?|announcer|break|encore|noodling|noodles|walk ?(?:on|off|in|out)|"
    r"house music|sound ?check|dead air|silence|ambien(?:ce|t)|thank ?(?:you|s)|speech|credits|set|fade ?(?:in|out)|test)"
    r"(?: ?(?:break|noise|music|only|\d+|intro|call))*$")
STOP = {"the", "a", "an", "of", "on", "in", "to", "my", "and", "jam", "song", "it", "you", "i", "me", "is",
        "for", "your", "up", "part", "pt", "ii", "iii", "iv", "new", "old", "love", "all"}
SEGUE = re.compile(r"\s*(?:-+\s*>+|=+>|>+|\u2192|~>)\s*")
ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "one": "i", "two": "ii", "three": "iii", "four": "iv"}


def words(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"['\u2018\u2019\u02bc`]", "", s).replace("&", " and ")
    w = re.sub(r"[^a-z0-9]+", " ", s).split()
    w = ["pt" if x in ("part", "pts", "parts") else x for x in w]
    # "pt I", "part 1" and a bare "1" are the same thing
    w = [x for i, x in enumerate(w) if not (x == "pt" and i + 1 < len(w) and w[i + 1] in ("1", "2", "3", "i", "ii", "iii"))]
    if len(w) > 1 and w[-1] in ROMAN:
        w[-1] = ROMAN[w[-1]]
    if len(w) > 1 and w[0] in ("the", "a", "an"):
        w = w[1:]
    return w


def key(s):
    return "".join(words(s))


def _numbers(w):
    return [x for x in w if x.isdigit() or x in ("i", "ii", "iii", "iv")]


@dataclass
class Resolved:
    status: str               # songs | filler | unknown | conflict
    readings: list = None     # [(quality, [frozenset(song_id), ...]), ...]


class Catalog:
    def __init__(self, songs):
        """songs: [{song_id, name}]"""
        self.by_key, self.names = {}, {}
        for g in songs:
            self.by_key.setdefault(key(g["name"]), set()).add(g["song_id"])
            self.names[g["song_id"]] = g["name"]
        self.aliases = {}
        for a, targets in ALIASES.items():
            ids = [frozenset(self.by_key.get(key(t), ())) for t in targets]
            if all(ids):
                self.aliases[key(a)] = ids

    def one(self, raw, show_ids):
        """Readings of a title that names one thing. None = not understood; [] = other song."""
        k, w = key(raw), words(raw)
        if not k:
            return None
        ids = self.by_key.get(k)
        if ids:
            if ids & show_ids:
                return [(EXACT, [frozenset(ids & show_ids)])]
        if k in self.aliases:
            seq = self.aliases[k]
            out = [(ALIAS, seq)] if all(s & show_ids for s in seq) else []
            if len(seq) > 1:
                out += [(ALIAS, [s]) for s in seq if s & show_ids]
            if out:
                return out
            if not ids:
                return []
        if ids:
            return []
        if FILLER.match(" ".join(w)):
            return None

        # Spelling: close to exactly one song, and closer to it than to any other song.
        if len(k) >= 6:
            def ratio(other):
                return difflib.SequenceMatcher(None, k, other, autojunk=False).ratio()
            scored = sorted(((ratio(o), o) for o in self.by_key
                             if abs(len(o) - len(k)) <= 0.3 * len(k)), reverse=True)[:2]
            if scored and scored[0][0] >= 0.86 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.05):
                best = self.by_key[scored[0][1]]
                same_numbers = any(_numbers(words(self.names[i])) == _numbers(w) for i in best)
                if same_numbers:
                    return [(FUZZY, [frozenset(best & show_ids)])] if best & show_ids else []

        # A shortened name: its words all belong to exactly one song played that night.
        strong = [x for x in w if x not in STOP and len(x) >= 4]
        if strong and not _numbers(w):
            hits = {i for i in show_ids if set(w) <= set(words(self.names[i]))}
            if len({key(self.names[i]) for i in hits}) == 1:
                return [(ALIAS if len(strong) > 1 else FUZZY, [frozenset(hits)])]
        # Initials, as in "EMG".
        if re.fullmatch(r"[A-Z]{3,6}", raw.strip()):
            hits = {i for i in show_ids if "".join(x[0] for x in re.findall(r"[a-z0-9]+", self.names[i].lower())) == k}
            if len(hits) == 1:
                return [(FUZZY, [frozenset(hits)])]
        return None

    def resolve(self, title, show_ids):
        t = clean(title)
        if not key(t):
            return Resolved("unknown")
        whole = self._part(t, show_ids)
        if whole:
            return Resolved("songs", whole)
        parts = [p for p in SEGUE.split(t) if key(p)]
        if len(parts) == 1:
            sub = [p for p in re.split(r"\s*(?:/|,|\+|;|\binto\b|&)\s*", parts[0]) if key(p)]
            if len(sub) > 1:
                res = [self._part(p, show_ids) for p in sub]
                kinds = [bool(r) or FILLER.match(" ".join(words(p))) for r, p in zip(res, sub)]
                if all(kinds):
                    parts = sub
        res = [(p, self._part(p, show_ids)) for p in parts]
        if any(r == [] for _, r in res):
            return Resolved("conflict")
        named = [r for _, r in res if r]
        if not named:
            filler = all(FILLER.match(" ".join(words(p))) for p in parts)
            return Resolved("filler" if filler else "unknown")
        # A segment nobody can read ("Jam") lowers the reading; filler does not.
        odd = [p for p, r in res if r is None and not FILLER.match(" ".join(words(p)))]
        readings = [(1.0, [])]
        for r in named:
            readings = [(min(q, q2), s + s2) for q, s in readings for q2, s2 in r][:16]
        if odd:
            readings = [(min(q, FUZZY), s) for q, s in readings]
        return Resolved("songs", readings)

    def _part(self, p, show_ids):
        r = self.one(p, show_ids)
        if r:
            return r
        trimmed = trim(p)
        if trimmed != p and key(trimmed):
            r2 = self.one(trimmed, show_ids)
            if r2 is not None:
                return r2
        return r


def clean(title):
    """Drop track numbers, times, file extensions, footnote marks and tease notes."""
    t = title.replace("\n", " ").strip()
    t = re.sub(r"(?i)\.(?:flac|mp3|shn|ogg|wav|m4a)$", "", t)
    t = re.sub(r"(?i)^\W*(?:(?:cd|disc|d|set|s|e)\s?\d{0,2}\s?[-_. ]?)?(?:track|trk|t)\s?\d{1,3}\b[\s.:_)-]*", "", t)
    t = re.sub(r"^\s*\d{1,3}\s*(?:[.):]|\s-\s|-\s)\s*(?=\S)", "", t)
    t = re.sub(r"^\s*0\d\s+(?=\S)", "", t)
    t = re.sub(r"[\[(]?\b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\b[\])]?", " ", t)
    t = re.sub(r"[\[(][^\])]*\b(?:teases?|quotes?|w/|with|feat|ft|f/|tuning|crowd|banter|false start|aborted)\b[^\])]*[\])]", " ", t, flags=re.I)
    t = re.sub(r"\[\d+\]|[*^#%@$\u2020\u2021+]+(?=\s|>|-|$)", " ", t)
    return re.sub(r"\s+", " ", t).strip(" -_.\t")


def trim(p):
    """Words added around a song's name."""
    p = re.sub(r"(?i)\s+(?:w/|with|feat\.?|ft\.?)\s+.*$", "", p)
    p = re.sub(r"(?i)[\[(]?\b(?:cont(?:'d|inued|\.)?|reprise|unfinished|acoustic|jam|fade|cut|debut|ftp|part \d of \d|encore)\b\.?[\])]?\s*$", "", p)
    p = re.sub(r"(?i)^(?:encore|e|e\d|set (?:\d|one|two|three))\s*[:\-]\s*", "", p)
    p = re.sub(r"\s*[\[(]\d[\])]\s*$", "", p)
    return p.strip(" -_.:")


HEADING = re.compile(r"(?i)^\W*(?:(?:set|cd|disc|disk)\s*(?:\d+|one|two|three|i{1,3})|encores?|first set|second set|third set|setlist|tracklist|track ?list)\W*$")
KEYED = re.compile(r"(?i)^\W*(?:.{0,40}?[^a-z])?(?:cd|disc|d|s|set)\s?(\d{1,2})[ _.-]?(?:track|trk|t)\s?(\d{1,3})(?!\d)[\s.:)\]_-]*(?:\.(?:flac|shn|mp3))?[\s:)\]_-]*(.+)$")
NUMBERED = re.compile(r"^\s*\(?(\d{1,3})\s*(?:[.):\]]|\s-|-|\s)\s*(\S.*)$")


def from_description(desc, tracks):
    """Track titles written in the item's description, if they can be tied to the files."""
    lines = [x.strip() for x in desc.split("\n") if x.strip() and not HEADING.match(x)]
    keyed = {}
    for x in lines:
        m = KEYED.match(x)
        if m:
            keyed.setdefault((int(m[1]), int(m[2])), m[3].strip())
    if keyed:
        from .inventory import file_order
        out = []
        for t in tracks:
            o = file_order(t["name"])
            out.append(keyed.get((o[1], o[2]), "") if o[0] == 0 else "")
        if sum(map(bool, out)) >= 0.8 * len(tracks):
            return out
        if len(keyed) == len(tracks):
            return [keyed[k] for k in sorted(keyed)]
        return None
    # Numbered lines: 1..n straight through, or restarting at each set.
    runs, cur = [], []
    for x in lines:
        m = NUMBERED.match(x)
        if not m or not re.search(r"[A-Za-z0-9]", m[2]):
            continue
        n = int(m[1])
        if cur and n == cur[-1][0] + 1:
            cur.append((n, m[2]))
        elif n == 1:
            if cur:
                runs.append(cur)
            cur = [(n, m[2])]
    if cur:
        runs.append(cur)
    flat = [t for r in runs for _, t in r]
    return flat if len(flat) == len(tracks) else None


def title_from_name(name):
    """A title inside the file name: 'goose2022-06-25s1t03 - Wake Up.flac' -> 'Wake Up'."""
    base = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", name.rsplit("/", 1)[-1]).replace("_", " ")
    m = re.search(r"(?i)(?:track|trk|t)[ -]?\d{1,3}(?!\d)[ .-]*(\D.*)?$", base)
    if m and re.search(r"(?i)\d|goose", base[:m.start()] + m[0][:4]):
        return (m[1] or "").strip()
    m = re.match(r"\s*\d{1,3}(?:-\d{1,3})?\s*[-. ]\s*([^\d\s].*)$", base)
    if m:
        return m[1].strip()
    return ""
