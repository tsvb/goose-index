"""Hand-made items in the shape archive.org documents. Nothing here came from archive.org."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SONGS = ["Arcadia", "Dripfield", "Loose Ends", "The Empress Of Organos", "Hungersite", "Silver Rising", "Jive I",
         "Jive II", "Jive Lee", "Seekers on the Ridge pt I", "Seekers on the Ridge pt II", "Madhuvan", "Atlas",
         "Atlas Dogs", "726", "Jam", "Crosseyed & Painless", "Drive", "Arrow", "Everything Must Go", "Moonrise",
         "Turned Clouds", "Borne", "A Western Sun", "Hot Tea", "Time to Flee"]
SONG_ID = {n: i + 1 for i, n in enumerate(SONGS)}


def show(show_id, date, songs, order=1, venue="Test Hall", city="Albany"):
    ps = []
    for i, (name, t) in enumerate(songs, 1):
        ps.append({"unique_id": f"{show_id}-{i}", "song_id": SONG_ID[name], "song": name, "set": "1", "position": i,
                   "track_time": t, "transition": ",", "is_jamchart": name == "Arcadia"})
    return {"show_id": show_id, "date": date, "show_order": order, "notes": None, "venue": venue, "city": city,
            "state": "NY", "performances": ps}


def setlists(shows):
    from harvest.setlists import track_seconds
    for s in shows:
        for p in s["performances"]:
            p["sec"] = track_seconds(p["track_time"])
    return {"songs": [{"song_id": i, "name": n} for n, i in SONG_ID.items()], "shows": shows}


def item(ident, tracks, length_as="seconds", **md):
    """tracks: [(file stem, title or None, seconds or None)]"""
    files = []
    for stem, title, sec in tracks:
        length = None if sec is None else (f"{sec:.2f}" if length_as == "seconds" else f"{sec // 60}:{sec % 60:02d}")
        f = {"name": f"{stem}.flac", "source": "original", "format": "Flac", "size": "3000", "md5": "0" * 32}
        d = {"name": f"{stem}.mp3", "source": "derivative", "original": f"{stem}.flac", "format": "VBR MP3",
             "size": "300", "md5": "1" * 32}
        for x in (f, d):
            if title is not None:
                x["title"] = title
            if length:
                x["length"] = length
        files += [f, d]
    files += [{"name": f"{ident}_meta.xml", "source": "metadata", "format": "Metadata", "size": "10"}]
    meta = {"identifier": ident, "mediatype": "etree", "collection": ["GooseBand", "etree"], "creator": "Goose",
            "title": f"Goose Live at Test Hall on {ident[5:15]}", "date": ident[5:15], "venue": "Test Hall",
            "coverage": "Albany, NY", "source": "Schoeps MK4 > Sound Devices MixPre-6",
            "lineage": "SD > Audacity > FLAC", "taper": "A Taper"}
    meta.update(md)
    return {"created": 1, "d1": "ia800001.us.archive.org", "dir": f"/1/items/{ident}", "files": files,
            "metadata": {k: v for k, v in meta.items() if v is not None},
            "server": "ia800001.us.archive.org", "workable_servers": ["ia800001.us.archive.org"]}


SET = [("Arcadia", "17:23"), ("Dripfield", "18:57"), ("Loose Ends", "2:17"), ("Hungersite", "19:33"),
       ("Seekers on the Ridge pt I", "6:15"), ("Seekers on the Ridge pt II", "4:36"), ("Madhuvan", "13:19")]
DATE = "2022-06-24"
