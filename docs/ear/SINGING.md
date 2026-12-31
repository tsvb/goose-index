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
