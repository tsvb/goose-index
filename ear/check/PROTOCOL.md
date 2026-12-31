# The blind jam-start check

The question: do the engine's jam starts land within 15 seconds of a listener's, on at least
80 of 100 songs?

Three roles. The **builders** make the maps. The **marker** (the owner, or someone they name)
listens. The **checker** runs the score; the marker can do this too, a builder cannot. The
builders never learn which songs were drawn, and never see a mark.

Run every command from `ear/`.

## 1. The builders publish the eligible list

    python -m check.draw eligible --maps <maps.jsonl> --songs data/performances.csv --out data/eligible.csv

It holds every performance of 10 minutes or longer that the engine was run on, one recording
each, including those where it found no jam or was unsure. It does not say what the engine found. Performances in
`practice.csv` are left out, because the builders see the marks made on those.

## 2. The marker draws, in private

    python -m check.draw draw --eligible data/eligible.csv --seed "<your own secret>" --out <private folder>/marks.csv

The draw is random but repeatable from the seed. It keeps the list's mix of lengths (10-15,
15-20, over 20 minutes) and takes songs in turn, so no song crowds out the rest. It gives 100
songs and 50 reserves. Keep the file and the seed outside the repository, and do not paste
either into a session that builds the engine.

## 3. The marker marks

Open the exact recording and file named in the row. Do not look at the engine's map first.

**The jam start** is the moment the band leaves the song's written form for the last and
longest time: the end of the final written passage before the longest unwritten stretch. That
is usually the end of a chorus or of a composed instrumental tag. A solo over the verse or
chorus changes, at the length every other version has it, is still the song.

- Write the file's own playback time in `startSec`, in seconds: 6:12 is `372`. Do not subtract
  crowd noise; the scorer does that.
- No jam in it? Leave `startSec` blank and mark the next reserve. Blanks are counted and reported.
- Stop at 100 marks. Delete the reserves you did not use.
- Unsure between two moments? Pick one. Do not skip a song because it is hard.

## 4. Mark 10 twice

At least a week later, mark the first 10 marked songs again without looking at the first
answers. Save them as a second file with the same columns.

    python -m check.agree --marks <private folder>/marks.csv --again <private folder>/again.csv

If the marker is within 15 seconds of themselves on only 8 of 10, an engine cannot be expected
to do much better. Ten songs give a rough idea, not a precise figure.

## 5. The checker scores

    python -m check.score --marks <private folder>/marks.csv --maps <maps.jsonl>

- **Headline:** the share of all marks where the engine is within 15 seconds, with a 95%
  interval. A withheld start (confidence below 0.5) is a miss. So is a song with no map.
- **Coverage:** the share of marks where the engine showed a start at all.
- A map made from a different recording than the one marked is a miss, unless the builders
  supplied a conversions file (`uniqueId,fromRecordingId,toRecordingId,rate,shiftSec`, where
  time on the second file = rate x time on the first + shift). It must cover recordings
  throughout the eligible list and be made before the score is run.
- 80 of 100 meets the goal. Its interval is about 71% to 87%, so 80 is a pass, not proof
  that the true rate is above 80%.

## 6. What goes back to the builders

The printed totals, and nothing else: no song, date, recording, or "it was early on the long
ones." Score a set of marks once, on a frozen engine. Scoring it again and again against
changing maps would let the builders work out the marks. If the engine changes after a score,
say so beside the new number, and draw new songs when you can.
