import { and, asc, eq, gte, sql } from "drizzle-orm";
import { db } from "@/db/client";
import { jamMaps, performances, shows, songs } from "@/db/schema";
import {
  CONFIDENCE_FLOOR,
  MIN_VERSIONS_COMPARED,
  placedJam,
  type JamMapView,
  type PlacedJam,
} from "@/lib/jam-maps/display";
import { CATALOG_TAG, cachedQuery, showDateTag, showIdTag } from "./cache";
import { showOrdinalSql } from "./show-ordinal";

/**
 * Reads over `jam_maps`. A performance may be mapped on several recordings;
 * every read here takes one, the contract's: highest confidence, ties to the
 * longer recording (then the recording id, so the answer is stable). A map
 * with no jam has no confidence and comes last.
 *
 * What may be shown is decided here, not in the components: a start below the
 * floor never leaves these functions.
 */
const bestFirst = () => [
  asc(jamMaps.uniqueId),
  sql`${jamMaps.jamConfidence} desc nulls last`,
  sql`${jamMaps.durationSec} desc`,
  asc(jamMaps.recordingId),
];

const jamColumns = {
  jamStartSec: jamMaps.jamStartSec,
  jamStartLow: jamMaps.jamStartLow,
  jamStartHigh: jamMaps.jamStartHigh,
  jamConfidence: jamMaps.jamConfidence,
  returnSec: jamMaps.returnSec,
  peakSec: jamMaps.peakSec,
};

/**
 * Preview deployments read the production database but never migrate it, so
 * until this table ships there a preview's pages would all fail on a missing
 * relation. A page without maps is the ordinary page, so that one error (and
 * no other) reads as none.
 */
async function noneIfUnmigrated<T>(read: Promise<T[]>): Promise<T[]> {
  try {
    return await read;
  } catch (e) {
    for (let err: unknown = e; err != null; err = (err as { cause?: unknown }).cause) {
      if ((err as { code?: unknown }).code === "42P01") {
        console.warn("[jam-maps] table jam_maps does not exist here; showing no maps");
        return [];
      }
    }
    throw e;
  }
}

/** The maps a show page may draw, one per performance, in no particular order. */
export async function getShowJamMaps(showId: number): Promise<JamMapView[]> {
  return noneIfUnmigrated(cachedQuery("getShowJamMaps", [showId], async () => {
    const rows = await db
      .selectDistinctOn([jamMaps.uniqueId], {
        uniqueId: jamMaps.uniqueId,
        source: jamMaps.source,
        recordingUrl: jamMaps.recordingUrl,
        durationSec: jamMaps.durationSec,
        energy: jamMaps.energy,
        versionsCompared: jamMaps.versionsCompared,
        changes: jamMaps.changes,
        ...jamColumns,
      })
      .from(jamMaps)
      .innerJoin(performances, eq(performances.uniqueId, jamMaps.uniqueId))
      .where(eq(performances.showId, showId))
      .orderBy(...bestFirst());
    return rows
      .filter((r) => r.versionsCompared >= MIN_VERSIONS_COMPARED)
      .map((r) => {
        const jam = placedJam(r);
        return {
          uniqueId: r.uniqueId,
          source: r.source,
          recordingUrl: r.recordingUrl,
          durationSec: r.durationSec,
          energy: r.energy,
          versionsCompared: r.versionsCompared,
          jam,
          withheldConfidence: jam ? null : r.jamConfidence,
          changes: jam ? r.changes : [],
        };
      });
  }, { tags: [CATALOG_TAG, showIdTag(showId)] }));
}

export type SongJamStart = { uniqueId: string; durationSec: number; versionsCompared: number; jam: PlacedJam };

/** Every placed jam start for a song. No energy: the performance table draws
 *  only the start, and a staple's curves would run to hundreds of kilobytes. */
export async function getSongJamStarts(songId: number): Promise<SongJamStart[]> {
  return noneIfUnmigrated(cachedQuery("getSongJamStarts", [songId], async () => {
    const rows = await db
      .selectDistinctOn([jamMaps.uniqueId], {
        uniqueId: jamMaps.uniqueId,
        durationSec: jamMaps.durationSec,
        versionsCompared: jamMaps.versionsCompared,
        ...jamColumns,
      })
      .from(jamMaps)
      .innerJoin(performances, eq(performances.uniqueId, jamMaps.uniqueId))
      .where(eq(performances.songId, songId))
      .orderBy(...bestFirst());
    return rows.flatMap((r) => {
      const jam = placedJam(r);
      if (!jam || r.versionsCompared < MIN_VERSIONS_COMPARED) return [];
      return [{ uniqueId: r.uniqueId, durationSec: r.durationSec, versionsCompared: r.versionsCompared, jam }];
    });
  }));
}

/** One entry of `GET /api/jam-maps/<date>`, the shape Yeti reads. */
export type ApiJamMap = {
  song: string;
  set: string | null;
  position: number | null;
  order: number;
  durationSec: number;
  jamStartSec: number;
  low: number;
  high: number;
  confidence: number;
  peakSec: number | null;
  returnSec: number | null;
  versionsCompared: number;
  engine: string;
  recordingUrl: string;
};

/** A date's maps at or above the floor (and never one the pages would hide), in setlist order. */
export async function getDateJamMaps(date: string): Promise<ApiJamMap[]> {
  return cachedQuery("getDateJamMaps", [date], async () => {
    const rows = await db
      .selectDistinctOn([jamMaps.uniqueId], {
        song: songs.name,
        setRank: sql<number>`case ${performances.setType} when 'Soundcheck' then 0 when 'Set' then 1 when 'Encore' then 2 else 3 end`,
        set: performances.setNumber,
        position: performances.position,
        order: sql<number>`${showOrdinalSql()}`,
        durationSec: jamMaps.durationSec,
        versionsCompared: jamMaps.versionsCompared,
        engine: jamMaps.engine,
        recordingUrl: jamMaps.recordingUrl,
        ...jamColumns,
      })
      .from(jamMaps)
      .innerJoin(performances, eq(performances.uniqueId, jamMaps.uniqueId))
      .innerJoin(shows, eq(shows.showId, performances.showId))
      .innerJoin(songs, eq(songs.songId, performances.songId))
      .where(and(eq(shows.showDate, date), gte(jamMaps.jamConfidence, CONFIDENCE_FLOOR)))
      .orderBy(...bestFirst());
    const setNo = (s: string | null) => s ?? "";
    return rows
      .sort((a, b) =>
        a.order - b.order ||
        a.setRank - b.setRank ||
        (setNo(a.set) < setNo(b.set) ? -1 : setNo(a.set) > setNo(b.set) ? 1 : 0) ||
        (a.position ?? 0) - (b.position ?? 0))
      .flatMap((r) => {
        const jam = placedJam(r);
        if (!jam || r.versionsCompared < MIN_VERSIONS_COMPARED) return [];
        return [{
          song: r.song, set: r.set, position: r.position, order: r.order, durationSec: r.durationSec,
          jamStartSec: jam.startSec, low: jam.low, high: jam.high, confidence: jam.confidence,
          peakSec: jam.peakSec, returnSec: jam.returnSec,
          versionsCompared: r.versionsCompared, engine: r.engine, recordingUrl: r.recordingUrl,
        }];
      });
  }, { tags: [CATALOG_TAG, showDateTag(date)] });
}
