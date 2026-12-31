import csv, json, subprocess, wave
import numpy as np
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
    maps = [x for v in [cli.versions()] for x in cli.some_versions((v, range(len(v))))]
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


def test_a_song_whose_versions_disagree_says_less():
    def song(walks):
        maps = [{"walked": w, "jam": {"confidence": 0.8}} for w in walks]
        cli.settle(maps)
        return [m["jam"]["confidence"] for m in maps]
    assert song([0] * 9 + [200]) == [0.8] * 10
    assert max(song([0] * 5 + [240] * 6)) < 0.2
    assert song([240] * 10) == [0.8] * 10
