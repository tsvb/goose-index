import type { JamMapChange } from "@/db/schema";

/**
 * Checks one line of an engine's `*.jsonl` against docs/ear/CONTRACT.md.
 *
 * Pure: the caller supplies the set of performance ids that exist. A map that
 * breaks the contract is refused with the reason, never repaired — a value
 * quietly clamped into range here would be drawn as a measurement.
 */

export const JAM_MAP_SCHEMA = 1;

/** The only audio a map may be made from, and where each one's link must lead. */
const SOURCE_HOSTS: Record<string, string> = {
  "archive.org": "archive.org",
  "bandcamp-purchase": "bandcamp.com",
};
const CHANGE_KINDS = ["tempo", "harmony", "texture"];

export type ValidJamMap = {
  uniqueId: string;
  recordingId: string;
  source: string;
  recordingUrl: string;
  engine: string;
  durationSec: number;
  songOffsetSec: number;
  energy: number[];
  jamStartSec: number | null;
  jamStartLow: number | null;
  jamStartHigh: number | null;
  jamConfidence: number | null;
  returnSec: number | null;
  peakSec: number | null;
  changes: JamMapChange[];
  versionsCompared: number;
  score: number | null;
};

export type JamMapVerdict = { ok: true; map: ValidJamMap } | { ok: false; reason: string };

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

class Refused extends Error {}

function text(v: unknown, name: string): string {
  if (typeof v !== "string" || v.trim() === "") throw new Refused(`${name} is missing`);
  return v;
}

function within(v: unknown, name: string, min: number, max: number): number {
  if (typeof v !== "number" || !Number.isFinite(v)) throw new Refused(`${name} is not a number`);
  if (v < min || v > max) throw new Refused(`${name} ${v} is outside ${min}–${max}`);
  return v;
}

/** The link is printed as an href, so it must be https and on the source's own site. */
function recordingUrl(v: unknown, source: string): string {
  const raw = text(v, "recording.url");
  const host = SOURCE_HOSTS[source];
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new Refused("recording.url is not a URL");
  }
  if (url.protocol !== "https:" || (url.hostname !== host && !url.hostname.endsWith(`.${host}`))) {
    throw new Refused(`recording.url is not an https link on ${host}`);
  }
  return raw;
}

function parseJam(raw: unknown, durationSec: number) {
  if (raw === null) return null;
  if (!isObj(raw)) throw new Refused("jam is neither an object nor null");
  const t = (k: string) => within(raw[k], `jam.${k}`, 0, durationSec);
  const tOrNull = (k: string) => (raw[k] === null ? null : t(k));
  const jam = {
    startSec: t("startSec"),
    low: t("low"),
    high: t("high"),
    confidence: within(raw.confidence, "jam.confidence", 0, 1),
    returnSec: tOrNull("returnSec"),
    peakSec: tOrNull("peakSec"),
  };
  if (!(jam.low <= jam.startSec && jam.startSec <= jam.high)) {
    throw new Refused("jam times out of order: low, startSec, high");
  }
  if (jam.returnSec !== null && jam.returnSec <= jam.startSec) {
    throw new Refused("jam times out of order: returnSec is not after startSec");
  }
  if (jam.peakSec !== null && (jam.peakSec < jam.startSec || jam.peakSec > (jam.returnSec ?? durationSec))) {
    throw new Refused("jam times out of order: peakSec is outside the jam");
  }
  return jam;
}

function parseChanges(raw: unknown, from: number, to: number, hasJam: boolean): JamMapChange[] {
  if (!Array.isArray(raw)) throw new Refused("changes is not a list");
  if (raw.length > 0 && !hasJam) throw new Refused("changes given without a jam");
  let last = from;
  return raw.map((c: unknown, i) => {
    if (!isObj(c)) throw new Refused(`changes[${i}] is not an object`);
    if (!CHANGE_KINDS.includes(c.kind as string)) throw new Refused(`changes[${i}].kind is unknown: ${String(c.kind)}`);
    const sec = within(c.sec, `changes[${i}].sec`, from, to);
    if (sec < last) throw new Refused(`changes out of order at changes[${i}]`);
    last = sec;
    return { sec, kind: c.kind as JamMapChange["kind"], strength: within(c.strength, `changes[${i}].strength`, 0, 1) };
  });
}

export function validateJamMap(raw: unknown, knownIds: ReadonlySet<string>): JamMapVerdict {
  try {
    if (!isObj(raw)) throw new Refused("not a JSON object");
    if (raw.schema !== JAM_MAP_SCHEMA) throw new Refused(`schema ${String(raw.schema)}, expected ${JAM_MAP_SCHEMA}`);

    const rec = raw.recording;
    if (!isObj(rec)) throw new Refused("recording is missing");
    const source = text(rec.source, "recording.source");
    if (!Object.hasOwn(SOURCE_HOSTS, source)) throw new Refused(`unknown source: ${source}`);

    const uniqueId = text(raw.uniqueId, "uniqueId");
    if (!knownIds.has(uniqueId)) throw new Refused(`unknown uniqueId: ${uniqueId}`);

    // Contract rule 1: a map never carries a path on someone's disk.
    const file = text(rec.file, "recording.file");
    if (/^(\/|\\|~|[a-z]:|file:)/i.test(file)) throw new Refused("recording.file is a path on a disk");

    const durationSec = within(raw.durationSec, "durationSec", 1, 4 * 3600);
    const energy = raw.energy;
    if (!Array.isArray(energy)) throw new Refused("energy is not a list");
    const expected = Math.ceil(durationSec);
    if (energy.length !== expected) {
      throw new Refused(`energy has ${energy.length} values, expected ${expected} for ${durationSec}s`);
    }
    if (!energy.every((e) => Number.isInteger(e) && e >= 0 && e <= 100)) {
      throw new Refused("energy has a value that is not a whole number 0–100");
    }

    const jam = parseJam(raw.jam, durationSec);
    const changes = parseChanges(raw.changes, jam?.startSec ?? 0, jam?.returnSec ?? durationSec, jam !== null);

    const versionsCompared = within(raw.versionsCompared, "versionsCompared", 0, 100_000);
    if (!Number.isInteger(versionsCompared)) throw new Refused("versionsCompared is not a whole number");

    return {
      ok: true,
      map: {
        uniqueId,
        recordingId: text(rec.id, "recording.id"),
        source,
        recordingUrl: recordingUrl(rec.url, source),
        engine: text(raw.engine, "engine"),
        durationSec,
        songOffsetSec: within(rec.songOffsetSec, "recording.songOffsetSec", 0, 24 * 3600),
        energy,
        jamStartSec: jam?.startSec ?? null,
        jamStartLow: jam?.low ?? null,
        jamStartHigh: jam?.high ?? null,
        jamConfidence: jam?.confidence ?? null,
        returnSec: jam?.returnSec ?? null,
        peakSec: jam?.peakSec ?? null,
        changes,
        versionsCompared,
        score: raw.score === null ? null : within(raw.score, "score", 0, 1),
      },
    };
  } catch (e) {
    if (e instanceof Refused) return { ok: false, reason: e.message };
    throw e;
  }
}
