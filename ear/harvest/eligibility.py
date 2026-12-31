"""Decide whether a tape may be used: eligible, review or excluded, always with reasons.

Rules, in order:
  1. Restricted, dark or non-audio items are excluded.
  2. Any sign, in the fields that say where the audio came from, of an official stream,
     webcast, broadcast or release excludes the item. The same words elsewhere (notes,
     description), or after a "not", send it to review: a person has to read them.
  3. What is left is eligible only with positive evidence of microphones in the audience.
     Anything holding a soundboard feed goes to review until a person has read the
     collection notice and said soundboards are allowed.
An override file can lift "review", never "excluded".
"""
import re

from . import config
from .util import printable, read_json

# Where the audio came from.
OFFICIAL = [
    ("nugs", r"\bnugs(?:\s*\.?\s*(?:net|tv))?\b|\blive\s?(?:goose|phish)\b"),
    ("stream", r"\b(?:web|live|video|audio|hd|4k|couch\s?tour)?[ -]?stream(?:s|ed|ing|er|rip)?\b|\blivestream\w*"),
    ("webcast", r"\bweb\s?-?casts?\b|\bsimulcasts?\b|\bcouch\s?tour\b|\bppv\b|\bpay[ -]per[ -]view\b"),
    ("broadcast", r"\bbroadcasts?\b|\bsirius(?:\s?xm)?\b|\bjam\s?on\b|\bfm\b|\bradio(?!\s+city)\b|\btelevision\b|\btv\b"),
    ("video site", r"\byou\s?-?tube\b|\byt\s?-?dlp?\b|\byoutube\s?-?dl\b|\btwitch\b|\bvimeo\b|\bfacebook\b|\binstagram\b|\bfans\.(?:com|live)\b|\bvolume\.com\b|\bmixlr\b"),
    ("Bandcamp", r"\bband\s?camp\b"),
    ("store or service", r"\bspotify\b|\btidal\b|\bqobuz\b|\bapple music\b|\bitunes\b|\bamazon music\b|\bdeezer\b|\bsoundcloud\b|\bhdtracks\b|\bweb[ -]?(?:dl|rip|flac)\b"),
    ("official release", r"\bofficial(?:ly)?\b|\bcommercial(?:ly)?\b|\bretail\b|\bmulti\s?-?track(?:s|ed)?\b|\bcd\s?rip\b|\bdvd\b|\bblu\s?-?ray\b"),
]
OFFICIAL = [(n, re.compile(p, re.I)) for n, p in OFFICIAL]
NEGATED = re.compile(r"\b(?:not?|non|never|without|isn'?t|wasn'?t|aren'?t|un)[\s-]+(?:\w+[\s-]+){0,3}$", re.I)

BOARD = re.compile(r"\bsbds?\b|\bsound\s?-?boards?\b|\bboard\s+(?:feed|patch|mix|tape|recording)\b|"
                   r"\b(?:console|desk|foh)\s+(?:feed|patch|mix|out)\b|\bstage\s?mix\b|\biem\b|\bin[ -]ear\s+(?:mix|feed|monitor)", re.I)
BOARD_AS_PLACE = re.compile(
    r"(?:\b(?:behind|front of|near|next to|beside|left of|right of|above|by|at|before|past|off|outside|inside|"
    r"(?:corner|side|rear|back|middle|center|row)(?:\s+of)?|location\s*[:\-])|@|"
    r"\d\s*(?:'|ft|feet)(?:\s+\w+)?)\s*(?:the\s+)?$", re.I)
BOARD_PLACE_AFTER = re.compile(r"^\s*(?:cage|rail|area|booth|riser|tent|barrier|canopy|enclosure|pit|/\s?lighting)\b", re.I)
MATRIX = re.compile(r"\bmatrix(?:ed)?\b|\bmtx\b", re.I)

# Words in the notes that say nothing about where the audio came from. Each was read in real
# notes: a promoted page or channel, setlist.fm credits, Radio City's web address, the "Sirius"
# the band opened with in December 2024, and requests to buy official merchandise or releases.
# A link to one video, a live post or a watch page stays in place, and so does "Sirius XM".
HARMLESS = re.compile(
    r"(?:https?://)?(?:www\.|m\.)?(?:facebook|instagram)\.com/(?![\w./?=&%-]*(?:/live|video|watch|reel))[\w./?=&%-]*"
    r"|\b(?:facebook|instagram)\s*:\s*@\w+"
    r"|(?:https?://)?(?:www\.)?youtube\.com/(?:@|channel/|user/|c/)[\w./-]*"
    r"|(?:https?://)?(?:www\.)?setlist\.fm\b[\w./?=&%-]*"
    r"|\bradio-city-music-hall\b"
    r"|\bsirius\b(?!\s?xm)(?!\s+(?:radio|satellite|broadcast|feed))"
    r"|\bofficial\s+(?:merch\w*|set\s?list|show\s+poster|poster|print)\b"
    r"|\b(?:buying|purchasing|purchase|buy)\s+official(?:ly)?\s+release[sd]?\b", re.I)

# Strong enough on its own to say "microphones in the room".
MICS = re.compile(
    r"\baud\b|\baudience\b|\bschoeps\b|\bneumann\b|\bkm\s?-?1[48]\d\b|\bmk\s?-?(?:4|5|8|21|22|41)v?\b|\bakg\b|\bck\s?-?(?:1|6[123]|8)\b|"
    r"\bdpa\b|\bb&k\b|\bsennheiser\b|\bmkh\s?-?\d+|\bmbho\b|\bmilab\b|\bbeyer(?:dynamic)?\b|\bbusman\b|"
    r"\baudio[ -]?technica\b|\bat\s?-?(?:8\d\d|3031|4\d{3}|853)\w?\b|\bchurch audio\b|\bca\s?-?(?:11|14)\b|"
    r"\bgefell\b|\bjosephson\b|\bline audio\b|\bcm[34]\b|\boktava\b|\btelefunken\b|\bnakamichi\b|\bearthworks\b|"
    r"\bsoundman\b|\bokm\b|\bsp-?cmc\b|\bnevaton\b|\bpeluso\b|\bavantone\b|\bcore sound\b|\bbinaurals?\b|"
    r"\b(?:cardioid|hypercardioid|supercardioid|subcardioid|omni)s?\b|\bortf\b|\bdin-?a\b|\bmic(?:s|rophones?)?\b|"
    r"\binternal mics?\b|\bblumlein\b|\bmid[ -]side\b", re.I)


def _norm(s):
    return re.sub(r"_", " ", s.replace("\u2019", "'"))


def _snip(s, m):
    return printable(s[max(0, m.start() - 40): m.end() + 40], 110)


def _find(patterns, s):
    """(name, negated, snippet) for each hit."""
    for name, rx in patterns:
        for m in rx.finditer(s):
            yield name, bool(NEGATED.search(s[max(0, m.start() - 40): m.start()])), _snip(s, m)


def board_hits(s):
    for m in BOARD.finditer(s):
        before = s[max(0, m.start() - 40): m.start()]
        if BOARD_AS_PLACE.search(before) or BOARD_PLACE_AFTER.search(s[m.end():]) or NEGATED.search(before):
            continue
        yield _snip(s, m)


def classify(rec, sbd_permitted=False):
    """rec: inventory.record(). Returns {verdict, kind, reasons}."""
    excluded, review = [], []
    creator = re.sub(r"[^a-z ]", "", rec["creator"].lower()).strip()
    cols = {c.lower() for c in rec["collection"]}

    if rec["dark"]:
        excluded.append("no metadata: the item is dark or removed")
    if rec["access-restricted-item"].lower() not in ("", "false"):
        excluded.append("access-restricted-item is set")
    for c in sorted(cols & {"stream_only", "inlibrary", "printdisabled", "lendinglibrary", "restricted"}):
        excluded.append(f"in the restricted collection {c}")
    if rec["mediatype"].lower() not in ("etree", "audio"):
        excluded.append(f"mediatype is {printable(rec['mediatype'], 30) or 'missing'}")
    if not rec["tracks"]:
        excluded.append("no original audio files")
    elif all(f["private"] for t in rec["tracks"] for f in t["files"]):
        excluded.append("every audio file is private")
    if config.COLLECTION.lower() not in cols:
        review.append(f"not listed in the {config.COLLECTION} collection")
    if creator and creator not in config.ARTIST_NAMES:
        review.append(f"creator is {printable(rec['creator'], 60)}")

    # The identifier and title name the source too ("goose2022-06-25.nugs.flac16").
    # The venue is taken out of the title first: "Radio City" is a place.
    title = rec["title"]
    if rec["venue"]:
        title = title.replace(rec["venue"], " ")
    origin = _norm("\n".join([rec["identifier"], title, rec["source"], rec["lineage"]]))
    aside = _norm("\n".join([rec["notes"], rec["description"], rec["subject"], rec["taper"], rec["transferer"]]
                            + [t["title"] for t in rec["tracks"]] + [t["name"] for t in rec["tracks"]]))
    if rec["venue"]:
        aside = aside.replace(_norm(rec["venue"]), " ")
    aside = HARMLESS.sub(" ", aside)
    for name, neg, snip in _find(OFFICIAL, origin):
        (review if neg else excluded).append(f"{name} {'denied' if neg else 'named'} in source fields: \"{snip}\"")
    for name, neg, snip in _find(OFFICIAL, aside):
        review.append(f"{name} mentioned in notes: \"{snip}\"")

    boards = list(board_hits(origin))
    asides = list(board_hits(aside))
    mics = MICS.search(origin) or MICS.search(aside)
    matrix = MATRIX.search(origin) or MATRIX.search(aside)
    if boards or asides:
        kind = "matrix" if matrix or (boards and mics) else "sbd"
        if not boards and mics:
            kind = "matrix" if matrix else "aud"
    elif matrix:
        kind = "matrix"
    elif mics:
        kind = "aud"
    else:
        kind = "unknown"

    if boards:
        if not sbd_permitted:
            review.append(f"holds a soundboard feed, not yet confirmed as permitted: \"{boards[0]}\"")
    elif asides:
        review.append(f"soundboard mentioned in notes: \"{asides[0]}\"")
    elif matrix and not mics:
        review.append("a matrix with no sources named")
    if kind == "unknown":
        review.append("nothing says how it was recorded")

    # keep reasons short: one per distinct text
    excluded, review = list(dict.fromkeys(excluded)), list(dict.fromkeys(review))
    verdict = "excluded" if excluded else "review" if review else "eligible"
    return {"verdict": verdict, "kind": kind, "reasons": excluded + review}


def load_overrides(s):
    """data/harvest/overrides.json, written by a person:
    {"sbd_permitted": false, "items": {"<identifier>": {"use": true, "why": "..."}}}"""
    return read_json(s.harvest_dir / "overrides.json", {}) or {}


def decide(rec, overrides):
    d = classify(rec, sbd_permitted=overrides.get("sbd_permitted") is True)
    o = (overrides.get("items") or {}).get(rec["identifier"])
    if isinstance(o, dict) and "use" in o:
        if o["use"] is False:
            d["verdict"] = "excluded"
            d["reasons"].insert(0, f"excluded by hand: {o.get('why', '')}")
        elif o["use"] is True and d["verdict"] == "review":
            d["verdict"] = "eligible"
            d["reasons"].insert(0, f"allowed by hand: {o.get('why', '')}")
    return d
