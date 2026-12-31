import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

EAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EAR))

from check.agree import agree  # noqa: E402
from check.common import Refused, read_marks, wilson  # noqa: E402
from check.draw import draw, eligible  # noqa: E402
from check.score import score  # noqa: E402


def a_map(uid, start=300., conf=.9, rec="r", off=5., dur=1000):
    jam = None if start is None else {"startSec": start, "confidence": conf}
    return (uid, rec), {"uniqueId": uid, "durationSec": dur, "jam": jam,
                        "recording": {"id": rec, "songOffsetSec": off}}


def test_offset_edge_withheld_unmatched_and_no_jam():
    marks = {str(i): ("r", 305.) for i in range(25)}
    maps = dict(a_map(str(i)) for i in range(20))                       # exact
    maps.update([a_map("20", 315.), a_map("21", 315.5), a_map("22", conf=.49), a_map("23", None)])
    out = score(marks, maps)                                            # 24 has no map
    assert out["marks"] == 25 and out["shareWithin15s"] == 21 / 25
    assert out["coverage"] == 22 / 25
    assert out["withheldCountedAsMisses"] == 2 and out["unmatchedCountedAsMisses"] == 1
    assert out["medianAbsErrorSecWhereShown"] == 0 and out["meets80Percent"]


def test_other_recording_is_a_miss_without_a_conversion():
    marks = {str(i): ("mine", 100.) for i in range(20)}
    maps = dict(a_map(str(i), start=205., off=5.) for i in range(20))
    assert score(marks, maps)["shareWithin15s"] == 0
    conv = {(str(i), "mine"): {"r": (1.1, 100.)} for i in range(20)}    # 210 on the file
    assert score(marks, maps, conv)["shareWithin15s"] == 1


def test_refuses_small_sets_and_hides_small_medians():
    marks = {str(i): ("r", 305.) for i in range(20)}
    with pytest.raises(Refused):
        score(dict(list(marks.items())[:19]), {})
    assert score(marks, dict([a_map("0")]))["medianAbsErrorSecWhereShown"] is None


def test_wilson():
    lo, hi = wilson(80, 100)
    assert round(lo, 3) == .711 and round(hi, 3) == .867


def write(path, rows, cols=("uniqueId", "recordingId", "startSec")):
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows([cols, *rows])
    return path


def cli(*args):
    return subprocess.run([sys.executable, "-m", *map(str, args)], cwd=EAR,
                          capture_output=True, text=True)


def test_cli_output_and_errors_never_name_a_mark(tmp_path):
    maps = tmp_path / "maps.jsonl"
    maps.write_text("\n".join(json.dumps(a_map(f"SECRET{i}")[1]) for i in range(20)))
    good = write(tmp_path / "m.csv", [(f"SECRET{i}", "r", 305) for i in range(20)] + [("B", "r", "")])
    r = cli("check.score", "--marks", good, "--maps", maps)
    out = json.loads(r.stdout)
    assert r.returncode == 0 and out["shareWithin15s"] == 1 and out["leftBlankNoJamHeard"] == 1
    assert "SECRET" not in r.stdout + r.stderr
    for bad in ([("SECRET1", "r", "6:12")], [("SECRET1", "r", 1), ("SECRET1", "r", 2)],
                [("SECRET1", "", 4)]):
        r = cli("check.score", "--marks", write(tmp_path / "b.csv", bad), "--maps", maps)
        assert r.returncode and "SECRET" not in r.stdout + r.stderr
        assert "Traceback" not in r.stderr
    maps.write_text(json.dumps({**a_map("SECRET1")[1], "recording": {"id": "r"}}))
    r = cli("check.score", "--marks", good, "--maps", maps)       # broken map, matched mark
    assert r.returncode and "SECRET" not in r.stderr and "Traceback" not in r.stderr


def test_marks_inside_the_repo_are_refused():
    with pytest.raises(Refused, match="outside"):
        read_marks(EAR / "data" / "marks.csv")


def test_agree():
    a = {str(i): ("r", 100. * i) for i in range(12)}
    b = {str(i): ("r", 100. * i + (30 if i == 0 else 4)) for i in range(10)}
    assert agree(a, b) == {"markedTwice": 10, "shareWithin15s": .9, "medianDifferenceSec": 4}
    with pytest.raises(Refused):
        agree(a, dict(list(b.items())[:9]))


def listing(n=600):
    return [{"uniqueId": str(i), "song": f"S{i % 7 if i % 3 else 0}",
             "minutes": str([11, 12, 17, 25][i % 4])} for i in range(n)]


def test_draw_is_repeatable_stratified_and_unique():
    rows = listing()
    got = draw(rows, "a")
    assert got == draw(rows[::-1], "a") != draw(rows, "b")
    assert len({r["uniqueId"] for r in got}) == 150
    bands = Counter(r["minutes"] in ("11", "12") for r in got[:100])
    assert bands[True] == 50
    assert max(Counter(r["song"] for r in got[:100]).values()) <= 25
    with pytest.raises(Refused):
        draw(rows[:100], "a")


def test_eligible_keeps_failures_and_hides_the_engine():
    maps = dict([a_map("1", None), a_map("2", conf=.1), a_map("3", dur=300),
                 a_map("4", rec="x", dur=900), a_map("4", rec="y", dur=950)])
    songs = {u: {"song": "S", "show_date": "2022-01-01"} for u in "1234"}
    rows = eligible(maps, songs)
    assert [(r["uniqueId"], r["recordingId"]) for r in rows] == [("1", "r"), ("2", "r"), ("4", "y")]
    assert not any("jam" in k.lower() or "conf" in k.lower() for r in rows for k in r)
    assert [r["uniqueId"] for r in eligible(maps, songs, {"2"})] == ["1", "4"]


def test_practice_songs_are_known_to_the_draw():
    from check.draw import seen
    assert len(seen()) >= 16
