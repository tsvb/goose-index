import copy

import pytest
from test_harvest_fixtures import DATE, SET, SONG_ID, item, setlists, show

from harvest import inventory, match, titles
from harvest.setlists import track_seconds

IDENT = f"goose{DATE}.mk4.flac16"
SECS = [track_seconds(t) for _, t in SET]
UID = [f"1-{i}" for i in range(1, 8)]


def run(tracks, shows=None, ident=IDENT, **md):
    data = setlists(copy.deepcopy(shows) if shows else [show(1, DATE, SET)])
    rec = inventory.record(ident, item(ident, tracks, **md))
    return match.match_item(rec, match.index_shows(data), titles.Catalog(data["songs"]))


def ties(r):
    return {tuple(t["files"]): tuple(t["unique_ids"]) for t in r["tracks"] if t["usable"]}


def named(extra=20, titles_=None):
    return [(f"goose2022-06-24s1t{i:02d}", titles_[i - 1] if titles_ else n, s + extra)
            for i, ((n, _), s) in enumerate(zip(SET, SECS), 1)]


def test_plain_show():
    r = run(named())
    assert [t["unique_ids"] for t in r["tracks"]] == [[u] for u in UID]
    assert all(t["usable"] and t["confidence"] >= 0.95 for t in r["tracks"])


def test_nicknames_segues_filler_and_typos():
    t = [("d1t01", "Crowd / Tuning", 90), ("d1t02", "01. Arcadia ->", 1050), ("d1t03", "Drip Field >", 1140), ("d1t04", "Loose Ends*", 150),
         ("d1t05", "Banter", 60), ("d1t06", "Hungersight [19:40]", 1180), ("d2t01", "Seekers On The Ridge Pts 1 & 2", 660), ("d2t02", "Madhu", 830)]
    r = run(t)
    got = ties(r)
    assert got[("d1t02.flac",)] == (UID[0],) and got[("d1t03.flac",)] == (UID[1],) and got[("d1t06.flac",)] == (UID[3],)
    assert got[("d2t01.flac",)] == (UID[4], UID[5]) and got[("d2t02.flac",)] == (UID[6],)
    assert {x["read_as"] for x in r["loose_files"]} == {"filler"}


def test_combined_file_and_split_song():
    t = [("t01", "Arcadia > Dripfield", 1043 + 1137 + 10), ("t02", "Loose Ends", 140), ("t03", "Hungersite", 700),
         ("t04", "Hungersite (cont.)", 490), ("t05", "Seekers pt 1", 375), ("t06", "Seekers pt 2", 280), ("t07", "Madhuvan", 810)]
    r = run(t)
    got, shapes = ties(r), {t["shape"] for t in r["tracks"]}
    assert got[("t01.flac",)] == (UID[0], UID[1])
    assert got[("t03.flac", "t04.flac")] == (UID[3],)
    assert got[("t05.flac",)] == (UID[4],)
    assert shapes == {"single", "combined", "split"}


def test_segue_note_is_not_a_combined_file():
    t = named(titles_=["Arcadia > Dripfield", "Dripfield", "Loose Ends", "Hungersite", "Seekers 1", "Seekers 2", "Madhuvan"])
    got = ties(run(t))
    assert got[("goose2022-06-24s1t01.flac",)] == (UID[0],) and got[("goose2022-06-24s1t02.flac",)] == (UID[1],)


def test_title_for_one_song_length_of_two_is_not_used():
    t = named()
    t = [("a01", "Arcadia", SECS[0] + SECS[1])] + [(f"a{i:02d}", x[1], x[2]) for i, x in enumerate(t[2:], 2)]
    r = run(t)
    assert ("a01.flac",) not in ties(r) and ("a02.flac",) in ties(r)


def test_setlist_in_description():
    desc = "Set 1:<br />d1t01 - Arcadia &gt;<br />d1t02 - Dripfield<br/>d1t03 Loose Ends<br>d1t04 - Hungersite<br>Set 2:<br>" \
           "d2t01 - Seekers on the Ridge pt I<br>d2t02 - Seekers on the Ridge pt II<br>Encore<br>d2t03 - Madhuvan"
    stems = ["d1t01", "d1t02", "d1t03", "d1t04", "d2t01", "d2t02", "d2t03"]
    r = run([(f"goose22-06-24{s}", None, None) for s in stems], description=desc)
    assert list(ties(r).values()) == [(u,) for u in UID]
    assert all(t["title_from"] == "description" for t in r["tracks"])


def test_numbered_setlist_restarting_each_set():
    desc = "1. Arcadia\n2. Dripfield\n3. Loose Ends\n4. Hungersite\n\n1. Seekers I\n2. Seekers II\n3. Madhuvan"
    r = run([(f"x{i:02d}", None, None) for i in range(1, 8)], description=desc)
    assert len(ties(r)) == 7


def test_description_with_the_wrong_number_of_lines_is_ignored():
    r = run([(f"x{i:02d}", None, None) for i in range(1, 8)], description="1. Arcadia\n2. Dripfield")
    assert r["status"] == "unmatched"


def test_untitled_tape_needs_the_lengths_to_agree():
    songs = SET + [("Drive", "19:23"), ("Arrow", "14:37")]
    secs = [track_seconds(t) for _, t in songs]
    sh = [show(1, DATE, songs)]
    r = run([(f"t{i:02d}", None, s + 10) for i, s in enumerate(secs, 1)], shows=sh)
    assert len(ties(r)) == 9 and {t["how"] for t in r["tracks"]} == {"order"}
    r = run([(f"t{i:02d}", None, 400 + 37 * i) for i in range(1, 10)], shows=sh)
    assert r["status"] == "unmatched"


def test_one_untitled_file_between_titled_neighbors():
    t = named()
    t[3] = (t[3][0], "Track 4", t[3][2])
    r = run(t)
    assert ties(r)[("goose2022-06-24s1t04.flac",)] == (UID[3],)


def test_song_played_twice():
    songs = [("Jive I", "10:00"), ("Jive Lee", "9:00"), ("Jive I", "4:00"), ("Arcadia", "15:00")]
    sh = [show(1, DATE, songs)]
    r = run([("t1", "Jive I", 610), ("t2", "Jive Lee", 550), ("t3", "Jive I", 250), ("t4", "Arcadia", 920)], shows=sh)
    assert list(ties(r).values()) == [("1-1",), ("1-2",), ("1-3",), ("1-4",)]
    # One Jive I file, no lengths, nothing between: which one cannot be known.
    r = run([("t1", "Jive I", None), ("t4", "Arcadia", None), ("t5", "Encore", 5)], shows=sh)
    assert ("t1.flac",) not in ties(r)


def test_another_songs_name_is_never_forced():
    songs = [("Atlas Dogs", "6:00"), ("Jive I", "9:00"), ("Arcadia", "15:00"), ("Hungersite", "12:00"), ("Borne", "7:00"), ("Drive", "9:00")]
    r = run([("t1", "Atlas", 365), ("t2", "Jive II", 545), ("t3", "Arcadia", 910), ("t4", "Hungersite", 730), ("t5", "Borne", 430), ("t6", "Drive", 550)],
            shows=[show(1, DATE, songs)])
    assert set(ties(r)) == {("t3.flac",), ("t4.flac",), ("t5.flac",), ("t6.flac",)}


def test_wrong_show_is_rejected():
    r = run([("t1", "Time to Flee", 700), ("t2", "Hot Tea", 700), ("t3", "Arcadia", 1050), ("t4", "Borne", 500), ("t5", "Drive", 900)])
    assert r["status"] == "unmatched" and not r["show_ids"]


def test_dates():
    assert run(named(), date="2022-06-25")["why"].startswith("its dates disagree")
    assert "no setlist" in run(named(), ident="goose2019-01-01.a")["why"]
    assert run(named(), ident="goose_tape", date=None, title="Goose 6/24/22 Test Hall")["status"] == "matched"
    assert run(named(), ident="goose_tape", date="[unknown]", title="Goose")["why"] == "no usable date"


TWO = [show(1, DATE, [("Atlas Dogs", "5:21"), ("Moonrise", "3:00"), ("Hungersite", "5:08"), ("Hot Tea", "7:25")], 1, "Fort Park", "Newport"),
       show(2, DATE, [("Drive", "19:23"), ("Arrow", "14:37"), ("Hungersite", "15:58"), ("Madhuvan", "13:19")], 2, "Blues Cafe", "Newport")]


def test_two_shows_in_a_day():
    late = [("t1", "Drive", 1180), ("t2", "Arrow", 890), ("t3", "Hungersite", 970), ("t4", "Madhuvan", 810)]
    early = [("t1", "Atlas Dogs", 330), ("t2", "Moonrise", 190), ("t3", "Hungersite", 320), ("t4", "Hot Tea", 460)]
    assert run(late, shows=TWO)["show_ids"] == [2]
    assert run(early, shows=TWO)["show_ids"] == [1]
    both = run(early + [(f"u{i}", b, c) for i, (_, b, c) in enumerate(late)], shows=TWO)
    assert both["show_ids"] == [1, 2] and len(ties(both)) == 8
    lone = run([("t3", "Hungersite", None)], shows=TWO, venue="", coverage="", title=f"Goose {DATE}")
    assert lone["status"] == "unmatched" and "does not say which" in lone["why"]


def test_hostile_metadata_does_not_crash():
    junk = ["\x1b[31mArcadia\x1b[0m", "<script>" * 500, "((((" * 200, ">" * 3000, "1. " * 500, "\u202egnol", "%s{0}"]
    r = run([(f"t{i}", t, 100) for i, t in enumerate(junk)], description="<" * 5000 + "d1t" * 3000)
    assert r["status"] == "unmatched"
    assert all("\x1b" not in x["title"] for x in r.get("loose_files", []))


@pytest.mark.parametrize("title,songs", [
    ("726", ["726"]), ("7/26", ["726"]), ("05 - 726 >", ["726"]), ("Crosseyed & Painless", ["Crosseyed & Painless"]),
    ("Crosseyed", ["Crosseyed & Painless"]), ("Empress", ["The Empress Of Organos"]), ("EMG", ["Everything Must Go"]),
    ("Jive II", ["Jive II"]), ("Jive 2", ["Jive II"]), ("Jam", ["Jam"]), ("Arcadia (w/ Drive tease)", ["Arcadia"]),
    ("Encore: Arcadia", ["Arcadia"]), ("Arcadia > Jam > Arcadia", ["Arcadia", "Jam", "Arcadia"]),
    ("Banter / Hot Tea", ["Hot Tea"]), ("Arcadia, Drive, Arrow", ["Arcadia", "Drive", "Arrow"])])
def test_titles(title, songs):
    cat = titles.Catalog([{"song_id": i, "name": n} for n, i in SONG_ID.items()])
    r = cat.resolve(title, set(SONG_ID.values()))
    assert r.status == "songs" and [set(s) for s in r.readings[0][1]] == [{SONG_ID[s]} for s in songs]


@pytest.mark.parametrize("title,status", [("Tuning", "filler"), ("Crowd Noise", "filler"), ("Encore Break", "filler"),
                                          ("Band Intros", "filler"), ("Jive", "unknown"), ("Track 05", "unknown"), ("", "unknown")])
def test_not_songs(title, status):
    cat = titles.Catalog([{"song_id": i, "name": n} for n, i in SONG_ID.items()])
    assert cat.resolve(title, set(SONG_ID.values())).status == status


def test_file_order():
    names = ["g-e1t01.flac", "g-s1t02.flac", "g-s2t01.flac", "g-s1t10.flac", "g-s1t01.flac"]
    assert sorted(names, key=inventory.file_order) == ["g-s1t01.flac", "g-s1t02.flac", "g-s1t10.flac", "g-s2t01.flac", "g-e1t01.flac"]
