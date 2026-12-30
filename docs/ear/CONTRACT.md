# Jam maps: the contract

One document that the engine (`ear/`), the site and Yeti all build against. If code and this
file disagree, one of them is a bug.

## What is measured

All times are **seconds from the start of the song on the recording named in the map**, where
0 is the first second of the song's own music (not of the file: tapers' tracks open with
crowd noise and banter, so `recording.songOffsetSec` says where in the file that zero is).

- **Jam start** — the moment the band leaves the song's written form for the last-and-longest
  time: the end of the final written passage before the longest unwritten stretch. Usually the
  end of a chorus or a composed instrumental tag. A solo played over the verse/chorus changes,
  at the length every other version has it, is still the song.
- **Return** — where written material comes back after that stretch, or null if it never does
  (segues, unfinished versions).
- **Peak** — the center of the highest sustained (about 20 s) energy inside the jam.
- **Changes** — seconds where the music changes character inside the jam (tempo, harmony,
  density/timbre), each with its kind and a strength.
- **Energy** — loudness plus brightness and onset density, one integer 0-100 per second,
  scaled within this recording. Two recordings' energies are not comparable as numbers.

## Rules

1. Measurements only. No audio, no path to audio on a private disk, no audio-derived data
   from which the music could be rebuilt. One value per second is the finest grain published.
2. A map is a **measurement**, never a curator's pick. It is drawn differently from
   `is_jamchart` and never sets or implies it.
3. `jam.confidence` below `CONFIDENCE_FLOOR` (0.5) means the start is withheld: the energy
   curve may be drawn, the start, peak and jump button may not.
4. A start travels with `low`/`high`, its likely range, and with `versionsCompared`.
5. Official-stream captures, nugs.net audio and Yeti downloads are never inputs. `source` is
   `archive.org` or `bandcamp-purchase`; anything else is rejected by the importer.

## The JSON (one line per map in `*.jsonl`)

```json
{
  "schema": 1,
  "engine": "ear-0.1.0",
  "uniqueId": "75459",
  "recording": {
    "source": "archive.org",
    "id": "goose2026-04-22.example.flac16",
    "file": "goose2026-04-22t07.flac",
    "url": "https://archive.org/details/goose2026-04-22.example.flac16",
    "songOffsetSec": 4.2
  },
  "durationSec": 1600,
  "energy": [12, 14, 15],
  "jam": {
    "startSec": 372.0, "low": 364.0, "high": 381.0, "confidence": 0.81,
    "returnSec": 1490.0, "peakSec": 1104.0
  },
  "changes": [{ "sec": 640.0, "kind": "harmony", "strength": 0.7 }],
  "versionsCompared": 41,
  "score": 0.92
}
```

- `uniqueId` is `performances.unique_id`. `energy` has `ceil(durationSec)` entries.
- `jam` is null when no jam was found; a found jam with low confidence keeps its numbers here
  and is withheld at display.
- `kind` is one of `tempo`, `harmony`, `texture`.
- `score` is the engine's ranking value, 0-1, or null. It orders jams; it is not a grade.
- A performance may have several recordings. Key: (`uniqueId`, `recording.id`). The site shows
  the one with the highest `jam.confidence`, ties to the longer recording.

## The site's table: `jam_maps`

`unique_id` (fk performances), `recording_id`, `source`, `recording_url`, `engine`,
`duration_sec`, `song_offset_sec`, `energy` (smallint[]), `jam_start_sec`, `jam_start_low`,
`jam_start_high`, `jam_confidence`, `return_sec`, `peak_sec`, `changes` (jsonb),
`versions_compared`, `score`, `imported_at`. Primary key (`unique_id`, `recording_id`).

## The endpoint Yeti reads: `GET /api/jam-maps/<YYYY-MM-DD>`

```json
{ "date": "2026-04-22", "maps": [
  { "song": "Yeti", "set": "1", "position": 1, "order": 1, "durationSec": 1600,
    "jamStartSec": 372, "low": 364, "high": 381, "confidence": 0.81, "peakSec": 1104,
    "returnSec": 1490, "versionsCompared": 41, "engine": "ear-0.1.0",
    "recordingUrl": "https://archive.org/details/..." }
] }
```

Only maps at or above the confidence floor that compared at least 2 other versions, the same
two tests the pages apply. A date with none answers 200 with `maps: []`;
a malformed date answers 400. `order` is the show's order on a multi-show date.

## A tape's clock is not the stream's clock

A map is timed on an audience tape; a listener in Yeti plays another recording of the same
night. Within a song the two run together, but track boundaries are cut differently. So a
time crosses over only when the two lengths agree: |stream track length - `durationSec`| <= 12
seconds. Outside that, Yeti offers no jump. When it does jump, it lands at `low`, not
`startSec`: arriving a few seconds early hears the turn; arriving late misses it.
