import { sql } from "drizzle-orm";
import { jamMaps, performances, type AppDb } from "@/db/schema";
import { chunk } from "@/lib/util";
import { validateJamMap, type ValidJamMap } from "./validate";

export type JamMapImportSummary = {
  read: number;
  stored: number;
  rejected: { line: number; reason: string }[];
  dryRun: boolean;
};

/**
 * Loads an engine's maps into `jam_maps`, one row per (performance, recording).
 * A line that breaks the contract is reported and left out; the rest go in.
 * Re-running the same file changes nothing but `imported_at`.
 */
export async function runJamMapImport(
  { db, jsonl, dryRun = false }: { db: AppDb; jsonl: string; dryRun?: boolean },
): Promise<JamMapImportSummary> {
  const known = new Set(
    (await db.select({ id: performances.uniqueId }).from(performances)).map((r) => r.id),
  );

  const rejected: JamMapImportSummary["rejected"] = [];
  const seen = new Set<string>();
  const good: ValidJamMap[] = [];
  let read = 0;

  jsonl.split("\n").forEach((text, i) => {
    if (text.trim() === "") return;
    read++;
    const line = i + 1;
    let raw: unknown;
    try {
      raw = JSON.parse(text);
    } catch {
      rejected.push({ line, reason: "not valid JSON" });
      return;
    }
    const verdict = validateJamMap(raw, known);
    if (!verdict.ok) {
      rejected.push({ line, reason: verdict.reason });
      return;
    }
    // One file naming a recording twice for one performance has two answers to
    // one question; the first stands and the second is reported.
    const key = JSON.stringify([verdict.map.uniqueId, verdict.map.recordingId]);
    if (seen.has(key)) {
      rejected.push({ line, reason: `repeats ${verdict.map.uniqueId} on ${verdict.map.recordingId}` });
      return;
    }
    seen.add(key);
    good.push(verdict.map);
  });

  if (!dryRun && good.length > 0) {
    await db.transaction(async (tx) => {
      for (const part of chunk(good, 100)) {
        await tx.insert(jamMaps).values(part).onConflictDoUpdate({
          target: [jamMaps.uniqueId, jamMaps.recordingId],
          set: {
            source: sql`excluded.source`,
            recordingUrl: sql`excluded.recording_url`,
            engine: sql`excluded.engine`,
            durationSec: sql`excluded.duration_sec`,
            songOffsetSec: sql`excluded.song_offset_sec`,
            energy: sql`excluded.energy`,
            jamStartSec: sql`excluded.jam_start_sec`,
            jamStartLow: sql`excluded.jam_start_low`,
            jamStartHigh: sql`excluded.jam_start_high`,
            jamConfidence: sql`excluded.jam_confidence`,
            returnSec: sql`excluded.return_sec`,
            peakSec: sql`excluded.peak_sec`,
            changes: sql`excluded.changes`,
            versionsCompared: sql`excluded.versions_compared`,
            score: sql`excluded.score`,
            importedAt: sql`now()`,
          },
        });
      }
    });
  }

  return { read, stored: dryRun ? 0 : good.length, rejected, dryRun };
}
