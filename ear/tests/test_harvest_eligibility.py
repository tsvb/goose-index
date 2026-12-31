import pytest
from test_harvest_fixtures import DATE, item

from harvest import eligibility, inventory

T = [("t01", "Arcadia", 1000)]


def judge(ident=f"goose{DATE}.flac16", permitted=False, overrides=None, **md):
    rec = inventory.record(ident, item(ident, T, **md))
    return eligibility.decide(rec, overrides or {"sbd_permitted": permitted})


def test_plain_audience_tape():
    d = judge()
    assert (d["verdict"], d["kind"], d["reasons"]) == ("eligible", "aud", [])


@pytest.mark.parametrize("source", [
    "nugs.net stream", "Nugs", "Webcast > PC", "Official web-cast", "YouTube rip", "You Tube > yt-dlp", "livestream capture",
    "Schoeps MK4 + nugs SBD matrix", "SiriusXM Jam On", "FM broadcast", "Bandcamp FLAC download", "WEB-DL", "HD stream > OBS",
    "official soundboard", "Couch Tour", "LiveGoose", "\uff4e\uff55\uff47\uff53 download", "Qobuz", "multitracks", "CBS TV"])
def test_official_captures_are_excluded(source):
    d = judge(source=source)
    assert d["verdict"] == "excluded" and d["reasons"]


@pytest.mark.parametrize("ident", [f"goose{DATE}.nugs.flac16", f"goose{DATE}_webcast_flac16"])
def test_identifier_names_the_source(ident):
    assert judge(ident=ident)["verdict"] == "excluded"


@pytest.mark.parametrize("md", [
    {"source": "Schoeps MK4, not the nugs release"},
    {"notes": "Please buy the soundboard from nugs.net"},
    {"description": "Synced to the YouTube video afterwards"},
    {"source": None, "lineage": None},
    {"source": "MixPre-6 > SD"},
    {"source": "SBD > Zoom H5"},
    {"source": "SBD + Schoeps MK4 matrix"},
    {"notes": "patched from the board feed"},
    {"creator": "Vasudo"},
    {"collection": ["etree"]},
])
def test_doubt_goes_to_review(md):
    d = judge(**md)
    assert d["verdict"] == "review" and d["reasons"]


@pytest.mark.parametrize("source", [
    "Schoeps MK41, 10' behind the soundboard", "AKG CK61 @ SBD", "Neumann KM140 right of SBD cage", "Audience, front of soundboard"])
def test_the_board_as_a_place_is_not_a_board_feed(source):
    assert judge(source=source)["verdict"] == "eligible"


def test_radio_city_is_a_venue():
    d = judge(venue="Radio City Music Hall", title=f"Goose Live at Radio City Music Hall on {DATE}", description="Radio City Music Hall")
    assert d["verdict"] == "eligible"


def test_kinds():
    assert judge(source="SBD > Zoom H5", permitted=True) == {"verdict": "eligible", "kind": "sbd", "reasons": []}
    assert judge(source="SBD + Schoeps MK4", permitted=True)["kind"] == "matrix"
    assert judge(source="Matrix of two audience mics: DPA 4061 + AKG CK63")["kind"] == "matrix"


@pytest.mark.parametrize("md", [{"access-restricted-item": "true"}, {"collection": ["GooseBand", "stream_only"]},
                                {"mediatype": "movies"}])
def test_restricted(md):
    assert judge(**md)["verdict"] == "excluded"


def test_dark_and_private():
    assert eligibility.decide(inventory.record("x", {}), {})["verdict"] == "excluded"
    raw = item("goose2022-06-24.a", T)
    for f in raw["files"]:
        f["private"] = "true"
    assert eligibility.decide(inventory.record("goose2022-06-24.a", raw), {})["verdict"] == "excluded"


def test_override_lifts_review_never_exclusion():
    ident = f"goose{DATE}.x"
    o = {"items": {ident: {"use": True, "why": "read"}}}
    assert judge(ident=ident, source="unknown", overrides=o)["verdict"] == "eligible"
    assert judge(ident=ident, source="nugs", overrides=o)["verdict"] == "excluded"
    o = {"items": {ident: {"use": False, "why": "bad"}}}
    assert judge(ident=ident, overrides=o)["verdict"] == "excluded"


@pytest.mark.parametrize("notes,verdict", [
    ("Follow https://www.facebook.com/SomeTapers and Instagram: @sometapers", "eligible"),
    ("From https://www.facebook.com/somepage/videos/123", "review"),
    ("Captured from Facebook Live", "review"),
    ("https://www.facebook.com/SomeTapers pulled from YouTube", "review")])
def test_a_promoted_page_is_not_a_source(notes, verdict):
    assert judge(notes=notes)["verdict"] == verdict


@pytest.mark.parametrize("notes,verdict", [
    ("Thanks https://www.facebook.com/SomeLiveMusicCollective", "eligible"),
    ("Setlist courtesy of setlist.fm ( https://www.setlist.fm/setlist/goose/2024/x.html )", "eligible"),
    ("Set 1: Sirius* > Madhuvan", "eligible"),
    ("Recorded off Sirius XM", "review"),
    ("Purchase the band's official merchandise.", "eligible"),
    ("This is the official release", "review"),
    ("Location: Left Front Corner Of Soundboard 10' High", "eligible"),
    ("Location: SBD, DIN A @ 12'", "eligible"),
    ("Setup Center Left - Front Row of the SBD", "eligible"),
    ("Location: 5th row. Mixed with SBD", "review"),
    ("Some patches from SBD in set 2", "review")])
def test_harmless_words_in_the_notes(notes, verdict):
    assert judge(notes=notes)["verdict"] == verdict
