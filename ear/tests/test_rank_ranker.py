import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rank import freeze as fz  # noqa: E402
from rank.data import seconds  # noqa: E402
from rank.evaluate import paired_bootstrap  # noqa: E402
from rank.features import NAMES, build  # noqa: E402
from rank.model import AUDIO, AudioAdjust, Ranker, audio_row, load_audio  # noqa: E402


def season(n_shows=90, seed=0):
    """Fake shows: picks depend on length and on the song."""
    rng = np.random.default_rng(seed)
    rows, d = [], date(2019, 1, 5)
    for s in range(n_shows):
        d += timedelta(days=int(rng.integers(1, 9)))
        for p in range(10):
            song = int(rng.integers(0, 15))
            sec = float(np.exp(rng.normal(6.3 + song / 40, 0.45)))
            z = 4 * (np.log(sec) - 6.9) + (song % 3 - 1) * 1.5
            rows.append(dict(uid=f"{s}-{p}", show=str(s), date=d, order=1, song_id=str(song),
                             song=f"S{song}", original=1, set_type="Set",
                             set="1" if p < 5 else "2", pos=p + 1, sec=sec,
                             trans=1 + int(rng.random() < .3),
                             pick=int(rng.random() < 1 / (1 + np.exp(-z)))))
    return rows


def same(a, b):
    return np.array_equal(a, b, equal_nan=True)


def test_seconds():
    assert seconds("22:05") == 1325 and seconds("1:02:03") == 3723
    assert np.isnan(seconds("")) and np.isnan(seconds(None)) and np.isnan(seconds("0:00"))


def test_no_label_from_tonight_or_later_reaches_a_row():
    rows = season()
    X = build(rows)
    cut = rows[500]["date"]
    flipped = [{**r, "pick": 1 - r["pick"]} if r["date"] >= cut else r for r in rows]
    upto = np.array([r["date"] <= cut for r in rows])
    X2 = build(flipped)
    assert same(X[upto], X2[upto])
    assert not same(X[~upto], X2[~upto])


def test_no_later_fact_reaches_a_row():
    rows = season()
    cut = rows[500]["date"]
    kept = [r for r in rows if r["date"] <= cut]
    assert same(build(rows)[:len(kept)], build(kept))


def test_label_delay_hides_recent_picks():
    rows = season()
    cut = rows[-1]["date"]
    recent = [{**r, "pick": 0} if (cut - r["date"]).days <= 30 else r for r in rows]
    last = [i for i, r in enumerate(rows) if r["date"] == cut]
    assert same(build(rows, 30)[last], build(recent, 30)[last])
    assert not same(build(rows)[last], build(recent)[last])


def test_longer_never_scores_lower():
    rows = season()
    X, y = build(rows), np.array([r["pick"] for r in rows])
    m = Ranker().fit(X, y)
    x = np.repeat(X[[600]], 20, axis=0)
    x[:, NAMES.index("log_len")] = np.linspace(5, 8, 20)
    assert (np.diff(m.score(x)) >= 0).all()


def a_map(uid="1-1", conf=.9, **jam):
    return {"uniqueId": uid, "durationSec": 1000, "energy": [20] * 300 + [60] * 700,
            "jam": {"startSec": 300.0, "confidence": conf, "returnSec": None, **jam},
            "changes": [{"sec": 100}, {"sec": 400}]}


def test_audio_row():
    got = dict(zip(AUDIO, audio_row(a_map())))
    assert got["jam_share"] == .7 and got["peak_height"] == 40 and got["n_changes"] == 1
    assert np.isnan(audio_row(a_map(conf=.4))).all()
    assert np.isnan(audio_row({**a_map(), "jam": None})).all()


def test_audio_helps_when_real_and_missing_audio_changes_nothing():
    rng = np.random.default_rng(1)
    m = rng.normal(size=600)
    A = rng.normal(size=(600, len(AUDIO)))
    y = (rng.random(600) < 1 / (1 + np.exp(-(m + 1.5 * A[:, 2])))).astype(int)
    A[::3] = np.nan
    adj = AudioAdjust().fit(m, A, y)
    assert adj.on and adj.b[2] > 1
    assert np.array_equal(adj.add(m, A)[::3], m[::3])
    few = np.where(np.arange(600)[:, None] < 20, A, np.nan)
    assert not AudioAdjust().fit(m, few, y).on


def test_whole_ranker_accepts_partial_audio():
    rows = season()
    X, y = build(rows), np.array([r["pick"] for r in rows])
    A = np.random.default_rng(2).normal(size=(len(rows), len(AUDIO)))
    A[::2] = np.nan
    s = Ranker().fit(X, y, A, [r["date"] for r in rows]).score(X, A)
    assert np.isfinite(s).all()


def test_load_audio_takes_the_most_confident_map(tmp_path):
    import json
    f = tmp_path / "m.jsonl"
    f.write_text("\n".join(json.dumps(m) for m in (a_map(conf=.6, startSec=500.), a_map(conf=.9))))
    A = load_audio([f], [{"uid": "1-1"}, {"uid": "x"}])
    assert A[0, 1] == .7 and np.isnan(A[1]).all()


def test_bootstrap_of_a_score_against_itself_is_zero():
    y = np.array([0, 1] * 50)
    s = np.arange(100.)
    r = paired_bootstrap(y, s, s, list(np.arange(100) // 5), reps=50)
    assert r["auc"]["lo"] == r["auc"]["hi"] == 0


def test_freeze_then_confirm(tmp_path):
    rows = season(200)
    old = [dict(r) for r in rows if int(r["show"]) < 130]
    late = [r for r in old if r["pick"]][-60:]           # picks not made yet at the freeze
    for r in late:
        r["pick"] = 0
    old[-5]["pick"] = 1
    rows[len(old) - 5]["pick"] = 1
    man = fz.freeze(old, [], tmp_path / "f", "x")
    assert {r["uid"] for r in late if not r["pick"]} <= {e["uniqueId"] for e in man["ranking"]}
    assert not {e["uniqueId"] for e in man["ranking"]} & set(man["alreadyPicked"])

    same_day = fz.confirm(man, tmp_path / "f", old, reps=50)
    assert same_day["newPicksAnyLength"] == 0 and "auc" not in same_day
    out = fz.confirm(man, tmp_path / "f", rows, min_picks=15, reps=100)
    assert out["newPicksOnFrozenList"] > 0 and out["newPicksOnLaterShows"] > 0
    assert out["auc"]["lo"] <= out["auc"]["diff"] <= out["auc"]["hi"]

    man["code"]["rank/features.py"] = "changed"           # frozen model no longer trusted
    out = fz.confirm(man, tmp_path / "f", rows, min_picks=1, reps=20)
    assert not out["codeUnchanged"] and out["newPicksOnLaterShows"] == 0


def test_a_freeze_pins_only_the_code_its_scores_use():
    assert not any(k.startswith("engine") for k in fz.code_hashes(sound=False))
    assert any(k.startswith("engine") for k in fz.code_hashes(sound=True))
    assert "rank/model.py" in fz.code_hashes(sound=False)


def test_frozen_score_does_not_depend_on_its_own_label():
    rows = season()
    X, y = build(rows), np.array([r["pick"] for r in rows])
    A = np.full((len(rows), len(AUDIO)), np.nan)
    ones = np.ones(len(rows), bool)
    tonight = np.array([r["show"] == "60" for r in rows])
    a = fz.crossfit(rows, X, A, y, ones, tonight)
    b = fz.crossfit(rows, X, A, np.where(tonight, 1 - y, y), ones, tonight)
    assert same(a, b)
