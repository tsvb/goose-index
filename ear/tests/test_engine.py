import numpy as np, pytest
from engine.features import extract, Features, SR, STEP
from engine.jam import analyze, energy_curve, two_state
from tests.synth import song, version


@pytest.fixture(scope="module")
def pack():
    s = song(3)
    v = [version(s, 100 + i, vamp=i % 2 == 0, returns=i % 4 != 3) for i in range(9)]
    return [extract(y) for y, _, _ in v], v


def test_starts_land_near_truth(pack):
    F, v = pack
    err = []
    for i in range(len(F)):
        m = analyze(F, i, [j for j in range(len(F)) if j != i])
        assert m.start is not None
        err.append(abs(m.start - v[i][1]))
        assert m.low <= m.start <= m.high
        assert m.start <= m.peak <= m.duration
    assert np.mean(np.array(err) <= 15) >= 0.8, err


def test_no_jam_is_null():
    s = song(5)
    F = [extract(version(s, 10 + i, jam=0 if i == 0 else None)[0]) for i in range(7)]
    assert analyze(F, 0, list(range(1, 7))).start is None


def test_too_few_versions_places_nothing(pack):
    F, _ = pack
    m = analyze(F, 0, [1])
    assert m.start is None and m.confidence == 0 and len(m.energy) == int(np.ceil(m.duration))


def test_unrelated_song_is_not_trusted():
    a = extract(version(song(1), 1)[0])
    others = [extract(version(song(50 + i), i)[0]) for i in range(5)]
    m = analyze([a, *others], 0, [1, 2, 3, 4, 5])
    assert m.start is None or m.confidence < 0.5


def test_features_round_trip(tmp_path, pack):
    F, _ = pack
    F[0].save(tmp_path / "x.npz")
    g = Features.load(tmp_path / "x.npz")
    assert g.treble.shape == F[0].treble.shape and abs(g.duration - F[0].duration) < 1e-2


def test_peak_stays_inside_the_jam():
    from engine.jam import peak
    loud_song = [90] * 100 + [40] * 50 + [60] * 20 + [40] * 30
    p = peak(loud_song, 100.6, 200)
    assert 155 <= p <= 165                      # not the song's last loud seconds
    assert peak(loud_song, 190.5, 200) is None  # too short to hold a peak


def test_confidence_asks_for_the_song_right_before_the_jam():
    from engine.jam import known_before
    yes, no = (lambda s: [True] * (2 * s)), (lambda s: [False] * (2 * s))
    k = lambda *x: np.array(sum(x, []))
    assert known_before(k(yes(200)), 400) == 1
    assert known_before(k(yes(100), no(90), yes(100)), 400) == 1        # a solo the song returns from
    assert known_before(k(yes(100), no(300), yes(100)), 320) < 0.2      # two rival open stretches
    assert known_before(k(yes(200), no(40)), 400) < 0.5                 # not written right before
    assert known_before(k(yes(15)), 400) < 0.3                          # hardly any song at all


def test_a_few_other_versions_can_object():
    from engine.jam import JamMap, second_opinion
    def m(start, shift=0):
        p = np.arange(800)
        return JamMap(0, 400, [], start=start, confidence=0.9, paths=np.array([p]), who=[0])
    a, b = m(100.0), m(300.0)
    a.who, b.who = [1], [0]
    second_opinion({0: a, 1: b})
    assert a.confidence < 0.5 and b.confidence < 0.5
    a, b = m(100.0), m(104.0)
    a.who, b.who = [1], [0]
    second_opinion({0: a, 1: b})
    assert a.confidence == b.confidence == 0.9


def test_a_start_with_few_versions_behind_it_is_shown_at_the_floor_and_no_higher():
    from engine.jam import JamMap, crowded, few
    def got(partners, before, length=700.0, start=200.0):
        m = JamMap(20.0, length, [], start=start, confidence=before * crowded(partners), partners=partners)
        was = m.confidence
        few({0: m})
        return m.confidence, was
    assert got(3, 0.9)[0] == 0.5                    # held back by the count alone
    for case in [(3, 0.45), (2, 1.0), (10, 0.52), (3, 0.9, 610.0), (9, 0.9)]:
        now, was = got(*case)
        assert now == was                           # doubtful anyway, untested, or shown already
    assert got(3, 0.9, 700.0, None)[0] < 0.5
