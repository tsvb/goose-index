from voice.rule import contradicts, flagged_songs


def test_a_verse_soon_after_the_start_then_a_long_jam_contradicts():
    assert contradicts([(20, 90), (160, 180)], 100, 900)


def test_singing_that_ends_the_song_does_not():
    assert not contradicts([(220, 260)], 100, 300)


def test_short_far_or_earlier_singing_does_not():
    assert not contradicts([(150, 157), (300, 330), (60, 108)], 100, 900)


def test_singing_after_the_shown_return_does_not():
    assert not contradicts([(200, 230)], 100, 190)


def test_the_unsung_stretch_stops_at_the_next_singing():
    assert not contradicts([(200, 210), (260, 280)], 100, 900)


def test_song_flags():
    T, F = True, False
    v = [("a", x) for x in (T, T, F, F)] + [("b", x) for x in (T, F, F, F, F, F)]
    v += [("c", T), ("c", T), ("d", T), ("d", T), ("d", F), ("e", T)]
    assert flagged_songs(v) == {"a", "c"}


def test_apply_only_lowers_what_is_contradicted():
    import pytest
    from voice.apply import apply
    m = {"engine": "e", "uniqueId": "1", "jam": {"startSec": 5, "confidence": 0.98}}
    v = {"songs": ["a"], "versions": ["2"]}
    assert apply(m, "a", v)["jam"] == {"startSec": 5, "confidence": 0.49}
    assert apply(m, "b", v)["jam"] == m["jam"]
    assert apply({**m, "uniqueId": "2"}, "b", v)["jam"]["confidence"] == 0.49
    assert apply({**m, "jam": None}, "a", v)["jam"] is None
    sure = {**m, "jam": {"confidence": 1.0}}
    assert apply(sure, "a", v)["jam"]["confidence"] < 0.5
    with pytest.raises(SystemExit):
        apply(apply(m, "a", v), "a", v)


def test_a_start_with_few_versions_may_have_no_singing_soon_after():
    from voice.rule import sung_soon
    assert sung_soon([(109, 175)], 100)          # nine seconds in: too soon for the main rule
    assert not sung_soon([(60, 92), (300, 320)], 100)
    assert not sung_soon([(130, 136)], 100)
