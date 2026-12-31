"""Noisy made-up tapes of the real setlists: how often is a usable tie wrong?

Needs data/setlists.json (python -m harvest.cli setlists); skipped without it. The noise is
our guess at what tapers do, so this bounds the matcher's logic, not its real error rate.
"""
import random

import pytest
from test_harvest_fixtures import item

from harvest import count, inventory, match, setlists, titles
from harvest.config import Settings

S = Settings()
pytestmark = pytest.mark.skipif(not S.setlists_path.exists(), reason="no setlist export")
SHORT = {"The Empress Of Organos": "Empress", "Madhuvan": "Madhu", "Wysteria Lane": "Wysteria", "Crosseyed & Painless": "Crosseyed"}


def typo(rng, s):
    i = rng.randrange(1, len(s) - 1) if len(s) > 7 else None
    return s if i is None else s[:i] + s[i + 1:]


def tape(rng, perfs, titled, timed=True):
    """[(title, seconds, {unique ids})] in order, with the usual mess."""
    out, i = [], 0
    if rng.random() < .4:
        out.append(("Intro" if titled else "", rng.randint(20, 120), set()))
    while i < len(perfs):
        p = perfs[i]
        r = rng.random()
        def nm(p):
            n = p["song"]
            if rng.random() < .3:
                n = SHORT.get(n, n)
            if rng.random() < .08:
                n = typo(rng, n)
            return n
        real = (p["sec"] or rng.randint(200, 900)) + rng.randint(-5, 45)
        if r < .04:                                   # missing from the tape
            i += 1
            continue
        if r < .12 and i + 1 < len(perfs):            # two songs in one file
            q = perfs[i + 1]
            t = f"{nm(p)} > {nm(q)}" if rng.random() < .7 else nm(p)
            out.append((t, real + (q["sec"] or rng.randint(200, 900)), {p["unique_id"], q["unique_id"]}))
            i += 2
        elif r < .16 and real > 200:                  # one song in two files
            cut = rng.randint(60, real - 60)
            out += [(nm(p), cut, {p["unique_id"]}), (nm(p) + " (cont)", real - cut, {p["unique_id"]})]
            i += 1
        else:
            t = nm(p) + rng.choice(["", "", " >", " ->", "*"])
            if rng.random() < .03:
                t = "Unknown"
            out.append((t, real, {p["unique_id"]}))
            i += 1
        if rng.random() < .1:
            out.append((rng.choice(["Tuning", "Crowd", "Banter", "Encore Break"]), rng.randint(15, 200), set()))
    return [(t if titled else "", s if timed else None, u) for t, s, u in out]


def measure(titled, timed, wrong_date=False, seed=7):
    rng = random.Random(seed)
    data = setlists.load(S)
    cat, by_date = titles.Catalog(data["songs"]), match.index_shows(data)
    shows = [s for s in data["shows"] if len(s["performances"]) >= 5]
    right = wrong = total = 0
    for sh in shows:
        t = tape(rng, sh["performances"], titled, timed)
        total += sum(len(u) for *_, u in t)
        date = rng.choice(shows)["date"] if wrong_date else sh["date"]
        ident = f"goose{date}.sim"
        raw = item(ident, [(f"t{i:02d}", a, b) for i, (a, b, _) in enumerate(t)], venue=sh["venue"], coverage=sh["city"])
        truth = {f"t{i:02d}.flac": u for i, (*_, u) in enumerate(t)}
        for tie in match.match_item(inventory.record(ident, raw), by_date, cat)["tracks"]:
            if tie["usable"]:
                ok = set(tie["unique_ids"]) == set().union(*(truth[f] for f in tie["files"]))
                if not ok:
                    print("  wrong:", tie["titles"], tie["lengths"], tie["songs"], tie["how"], tie["length_fit"], tie["margin"])
                right, wrong = right + ok * len(tie["unique_ids"]), wrong + (not ok) * len(tie["unique_ids"])
    print(f"titled={titled} timed={timed} wrong_date={wrong_date}: right {right} wrong {wrong} of {total}")
    return right, wrong, total


@pytest.mark.parametrize("titled,timed,reach", [(True, True, .85), (True, False, .6), (False, True, 0)])
def test_usable_ties_are_right(titled, timed, reach):
    right, wrong, total = measure(titled, timed)
    assert wrong <= 0.01 * max(1, right + wrong) and right >= reach * total


def test_a_wrong_date_yields_almost_nothing():
    right, wrong, total = measure(True, True, wrong_date=True)
    assert wrong <= 0.005 * total


def test_target_groups_exist():
    long_unpicked, picks = count.targets(setlists.load(S))
    print(len(long_unpicked), len(picks))
    assert len(long_unpicked) > 500 and len(picks) > 800
