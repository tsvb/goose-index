import type { JamMapChange } from "@/db/schema";

/** Below this, a jam start is withheld: the energy curve may be drawn, but no
 *  start, peak or jump (docs/ear/CONTRACT.md, rule 3). The one definition. */
export const CONFIDENCE_FLOOR = 0.5;

/** The start is found by comparing versions of a song, so a map made from
 *  fewer than two compared nothing, and the pages draw nothing for it. */
export const MIN_VERSIONS_COMPARED = 2;

export type PlacedJam = {
  startSec: number;
  low: number;
  high: number;
  confidence: number;
  returnSec: number | null;
  peakSec: number | null;
};

export type JamMapView = {
  uniqueId: string;
  source: string;
  recordingUrl: string;
  durationSec: number;
  energy: number[];
  versionsCompared: number;
  /** The jam, when its start may be shown. */
  jam: PlacedJam | null;
  /** Set when a jam was found but its start is withheld: how sure the engine was. */
  withheldConfidence: number | null;
  /** Empty unless `jam` is set: the changes would give the place away. */
  changes: JamMapChange[];
};

export type JamColumns = {
  jamStartSec: number | null;
  jamStartLow: number | null;
  jamStartHigh: number | null;
  jamConfidence: number | null;
  returnSec: number | null;
  peakSec: number | null;
};

/** The jam as it may be shown, or null when there is none or it is withheld. */
export function placedJam(r: JamColumns): PlacedJam | null {
  if (r.jamStartSec == null || r.jamStartLow == null || r.jamStartHigh == null || r.jamConfidence == null) return null;
  if (r.jamConfidence < CONFIDENCE_FLOOR) return null;
  return {
    startSec: r.jamStartSec,
    low: r.jamStartLow,
    high: r.jamStartHigh,
    confidence: r.jamConfidence,
    returnSec: r.returnSec,
    peakSec: r.peakSec,
  };
}

/** Seconds as "6:12", or "72:14" past the hour: a place in a track, so it
 *  never rounds to hours and minutes the way a set length does. */
export function clock(sec: number): string {
  const s = Math.round(sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Rounded down, so a value under the floor can't print as the floor. */
export function confidenceText(c: number): string {
  return (Math.floor(c * 100 + 1e-9) / 100).toFixed(2);
}

export function recordingCredit(source: string): string {
  return source === "archive.org" ? "an audience recording on archive.org" : "the Bandcamp release";
}
