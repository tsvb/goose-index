# Singing as a check on jam starts

Every jam start so far comes from comparing versions of a song with each other. Singing is separate
evidence: a jam starts after the last written passage, so a sung verse just after a shown start
suggests that the start is too early. It can only count against a start. It cannot confirm one, and
it says nothing about a start placed too late or inside an instrumental passage.

Detector: Spleeter 2stems weights (Deezer; MIT code, no separate statement for the weights) plus
Silero voice detection (MIT). Recordings are the permitted audience tapes, deleted after measuring.
Nobody has checked the detector by ear.

## Pilot (December 31, 2026)

80 recordings, 8 of them for tuning. On 48 confident starts in 8 songs, 2 had 8 seconds or more of
singing 10 to 90 seconds after the start. Moving the same starts 60 seconds earlier flagged 42 of
48, 30 seconds earlier 24, and 20 seconds earlier 9. It did not settle "Arrow" or "Rosewood Heart."

## Rule for the wider run

Written before the wider run, and after the pilot. Up to six versions of each of the 97 songs that
show a start, picked by hash; practice jams left out.

A version **contradicts** its start when all of these hold:

1. One sung run of 8 seconds or more begins 10 to 150 seconds after the start, before any shown
   return.
2. After the last such run, the unsung stretch (up to the next run of 8 seconds or more, the shown
   return or the end) is longer than the stretch from the start to the first such run. Otherwise
   the start still opens the longer stretch, and the singing may be a return.

A **song** is flagged when at least half its versions contradict, with four or more tested, or all
of them with two or three tested. One tested version never flags a song.

- Flagged song: every start it shows is withheld.
- Contradicting version in a song that isn't flagged: that version's start is withheld.
- Nothing is ever shown, moved or made more confident because of singing.

Reported beside the result: the same rule on the starts moved 60 and 30 seconds earlier, and on
later places in the same jams, which gives the rate at which it fires by chance.

## Result (December 31, 2026)

504 recordings of 97 songs, none failed; 503 left enough of the jam to test.

| Starts | Versions contradicted | Songs flagged |
|---|---|---|
| As shown | 28 of 503 | 2 of 97 |
| Moved 60 s earlier | 206 of 503 | 40 of 97 |
| Moved 30 s earlier | 51 of 504 | 3 of 97 |
| Moved 200 s later | 7 of 322 | 1 of 73 |
| Moved 300 s later | 2 of 241 | 0 of 64 |

Flagged: "Turned Clouds" (5 of 6) and "Madhuvan" (3 of 6, the least that flags a song, with the
singing at different places in the three). "Turned Clouds" was one of the two tuning songs, and its
late singing was already known when the rule was written. Without the pilot's tapes, 22 of 445
versions were contradicted.

Applied, the rule withheld the start of 122 performances, 102 of them in those two songs: 1,633
performances showed a start before and 1,511 after. A start that passed is not confirmed. Moved a
minute early, a start is caught only about 4 times in 10.

### More tapes of the two flagged songs

Later the same day, more recordings of the two flagged songs were measured for another test
([TRIED.md](TRIED.md)). "Turned Clouds" was contradicted in 5 of 6 added versions, so 10 of 12 in all.
"Madhuvan" was contradicted in 0 of 5, so 3 of 11, which is under the half that flags a song.

"Madhuvan" stays withheld. Only disputed songs got extra tapes, so lifting its flag would mean
measuring until the answer changed, and 3 of 11 is still well above the 28 of 503 over all songs. The
flag rests on thin evidence, and this is the weakest call the check makes.

### Starts with few versions

16 starts shown only at the floor ([SPARSE.md](SPARSE.md)) were measured later the same day, which makes
519 starts tested and 29 contradicted, with the same two songs flagged. These 16 face a stricter test,
described there. After it, 1,524 performances show a start.

## Running it again

From `ear/`, after a remap (`python -m engine.cli map` writes `data/maps.engine.jsonl`):

    python -m voice.sample    # which recordings to measure
    python -m voice.run       # measures the ones not measured yet
    python -m voice.score     # writes voice/verdicts.json
    python -m voice.apply data/maps.engine.jsonl data/maps.jsonl    # will not overwrite

The verdicts belong to the starts they were made from, so a remap that moves starts needs new ones.
