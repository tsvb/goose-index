/** A contract-valid map line for tests, short enough to read. */
export function jamMapLine(over: Record<string, unknown> = {}, recording: Record<string, unknown> = {}) {
  return {
    schema: 1,
    engine: "ear-0.1.0",
    uniqueId: "p1",
    recording: {
      source: "archive.org",
      id: "goose2026-04-22.a",
      file: "goose2026-04-22t07.flac",
      url: "https://archive.org/details/goose2026-04-22.a",
      songOffsetSec: 4.2,
      ...recording,
    },
    durationSec: 99.5,
    energy: Array.from({ length: 100 }, (_, i) => i),
    jam: { startSec: 40, low: 36, high: 47, confidence: 0.81, returnSec: 90, peakSec: 70 },
    changes: [{ sec: 50, kind: "harmony", strength: 0.7 }, { sec: 60, kind: "tempo", strength: 0.2 }],
    versionsCompared: 41,
    score: 0.92,
    ...over,
  };
}
