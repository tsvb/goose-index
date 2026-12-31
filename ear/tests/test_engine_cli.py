import csv, json, subprocess, wave
import numpy as np
from types import SimpleNamespace
from engine import jam
from engine.jam import JamMap, settle
from engine import cli
from engine.features import SR
from tests.synth import song, version


def test_files_to_maps(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "DATA", tmp_path)
    s, got, rows, truth = song(3), {}, [], {}
    for i in range(6):
        y, st, _ = version(s, 100 + i)
        d = tmp_path / "audio" / f"tape{i}"; d.mkdir(parents=True)
        cut = len(y) // 2 if i == 2 else len(y)   # one tape splits the song across two files
        names = []
        for k, part in enumerate([y[:cut], y[cut:]]):
            if not len(part): continue
            name = f"t{k}.wav"; names.append(name)
            with wave.open(str(d / name), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((part * 32000).astype("<i2").tobytes())
            assert cli.main(["extract", str(d / name)]) == 0
        for k, name in enumerate(names):
            got[f"tape{i}/{name}"] = {"identifier": f"tape{i}", "file": name, "path": f"audio/tape{i}/{name}",
                                      "for": [{"unique_ids": [str(i)], "shape": "split" if len(names) > 1 else "single", "part": k, "parts": len(names)}]}
        rows.append({"unique_id": str(i), "song_id": "7", "show_date": f"2022-01-0{i + 1}"}); truth[str(i)] = st
    (tmp_path / "harvest").mkdir(); (tmp_path / "harvest" / "fetched.json").write_text(json.dumps(got))
    with open(tmp_path / "performances.csv", "w") as f:
        w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
    maps = [cli.as_json(v[i], m) for v in [cli.versions()] for i, m in cli.some_versions((v, range(len(v)))).items()]
    assert len(maps) == 6
    for m in maps:
        assert len(m["energy"]) == int(np.ceil(m["durationSec"]))
        j = m["jam"]
        assert abs(j["startSec"] + m["recording"]["songOffsetSec"] - truth[m["uniqueId"]]) <= 15
        assert 0 <= j["low"] <= j["startSec"] <= j["high"] <= m["durationSec"]


def test_same_night_is_never_a_partner():
    vs = [{"uniqueId": str(i // 2), "id": f"t{i}", "file": "a", "date": f"20{10 + i // 2}-01-01"} for i in range(100)]
    vs = [dict(v, date=f"20{10 + int(v['uniqueId']) % 15}-01-01") for v in vs]
    for i in (0, 1, 50):
        p = cli.partners(vs, i)
        assert len({vs[j]["uniqueId"] for j in p}) == len(p) == cli.MAX_PARTNERS
        assert vs[i]["uniqueId"] not in {vs[j]["uniqueId"] for j in p}


def test_a_long_intro_is_not_trimmed_as_crowd_noise():
    assert cli.seconds("1:02:03") == 3723 and cli.seconds("") is None
    assert cli.lead_in(282, 1124, 1110) == 14      # versions agree late, but the file is only 14 s over
    assert cli.lead_in(5, 1124, 1110) == 5
    assert cli.lead_in(5, 1100, 1110) == 0
    assert cli.lead_in(282, 1124, None) == 30      # no listed time to go by


def disputed(drift):
    """Eight versions sharing chords to 7:30 and a melody to 3:20; half notice the melody."""
    maps = {}
    for i in range(8):
        paths = []
        for j in range(8):
            if j == i:
                continue
            p = np.arange(1200)
            p[600:] += int(2 * (drift[j] - drift[i]))
            paths.append(p)
        walked = 250.0 if i % 2 else 0.0
        maps[i] = JamMap(0.0, 600.0, [50] * 600, start=450.0 - walked, low=440.0, high=460.0, confidence=0.7,
                         walked=walked, sure=0.8, chords=450.0, end=600.0, paths=np.array(paths),
                         who=[j for j in range(8) if j != i])
    return maps


def test_versions_settle_a_disputed_stretch_together(monkeypatch):
    monkeypatch.setattr(jam, "changes", lambda *a: [])
    f = SimpleNamespace(duration=600.0)
    loose = disputed([0, 40, -30, 25, -45, 10, 60, -15])
    assert settle(loose, lambda i: f) > jam.LOOSE
    assert all(abs(m.start - 200) <= 10 and m.confidence >= 0.5 for m in loose.values())
    fixed = disputed([0, 1, -1, 0, 1, 0, -1, 0])
    assert settle(fixed, lambda i: f) < jam.FIXED
    assert all(m.start == 450 and m.confidence >= 0.5 for m in fixed.values())
    unclear = disputed([0, 8, -4, 12, 4, -8, 10, 2])
    settle(unclear, lambda i: f)
    assert all(m.confidence == 0 for m in unclear.values())


def test_a_solo_inside_the_song_is_not_the_jam():
    f = lambda sec: int(sec / jam.STEP)
    line = np.full(f(450), 0.5)
    line[f(200):] = 0.05
    assert abs(jam.leave_vamp(line, 0, f(450))[0] - f(200)) <= 4       # never comes back: jam
    line[f(300):] = 0.5
    assert jam.leave_vamp(line, 0, f(450))[0] >= f(440)                # the melody returns: song
    line[f(360):] = 0.05
    assert abs(jam.leave_vamp(line, 0, f(450))[0] - f(360)) <= f(10)   # returns, then leaves


def test_a_start_the_other_versions_dispute_is_not_shown():
    maps = disputed([0] * 8)
    for m in maps.values():
        m.start, m.confidence = 450.0, 0.8
    maps[0].start = 380.0
    jam.second_opinion(maps)
    assert maps[0].confidence == 0 and all(maps[i].confidence == 0.8 for i in range(1, 8))
    for i, m in maps.items():
        m.start, m.confidence = (380.0 if i % 2 else 450.0), 0.8
    jam.second_opinion(maps)
    assert all(m.confidence < 0.5 for m in maps.values())
