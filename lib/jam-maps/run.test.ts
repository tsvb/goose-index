import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { eq, sql } from "drizzle-orm";
import { makeTestDb } from "@/db/testing";
import * as schema from "@/db/schema";
import { runJamMapImport } from "./run";
import { jamMapLine } from "./fixture";

const ctx = await makeTestDb();
afterAll(() => ctx.close());

const file = (...maps: unknown[]) => maps.map((m) => JSON.stringify(m)).join("\n") + "\n";

beforeEach(async () => {
  await ctx.db.execute(sql`truncate artists, songs, shows, performances, jam_maps cascade`);
  await ctx.db.insert(schema.artists).values({ artistId: 1, name: "Goose" });
  await ctx.db.insert(schema.songs).values({ songId: 1, name: "Arcadia" });
  await ctx.db.insert(schema.shows).values({ showId: 1, showDate: "2026-04-22", artistId: 1 });
  await ctx.db.insert(schema.performances).values({ uniqueId: "p1", showId: 1, songId: 1 });
});

describe("runJamMapImport", () => {
  it("stores a map as measured, and never touches the curator's flag", async () => {
    expect(await runJamMapImport({ db: ctx.db, jsonl: file(jamMapLine()) })).toEqual({ read: 1, stored: 1, rejected: [], dryRun: false });
    const [row] = await ctx.db.select().from(schema.jamMaps);
    expect(row.energy).toEqual(jamMapLine().energy);
    expect(row.changes).toEqual(jamMapLine().changes);
    expect(row).toMatchObject({ durationSec: 99.5, jamStartSec: 40, jamConfidence: 0.81, versionsCompared: 41 });
    const [perf] = await ctx.db.select().from(schema.performances);
    expect(perf.isJamchart).toBe(false);
  });

  it("replaces a map for the same recording and keeps another recording beside it", async () => {
    await runJamMapImport({ db: ctx.db, jsonl: file(jamMapLine()) });
    await runJamMapImport({
      db: ctx.db,
      jsonl: file(jamMapLine({ engine: "ear-0.2.0", jam: null, changes: [], score: null }), jamMapLine({}, { id: "other" })),
    });
    const rows = await ctx.db.select().from(schema.jamMaps).orderBy(schema.jamMaps.recordingId);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toMatchObject({ engine: "ear-0.2.0", jamStartSec: null, jamConfidence: null, changes: [], score: null });
  });

  it("reports bad lines by number and stores the rest", async () => {
    const jsonl = `${JSON.stringify(jamMapLine({ uniqueId: "gone" }))}\n\nnot json\n${file(jamMapLine(), jamMapLine())}`;
    const s = await runJamMapImport({ db: ctx.db, jsonl });
    expect(s).toMatchObject({ read: 4, stored: 1 });
    expect(s.rejected.map((r) => r.line)).toEqual([1, 3, 5]);
    expect(s.rejected[2].reason).toMatch(/repeats p1/);
  });

  it("writes nothing on a dry run", async () => {
    expect(await runJamMapImport({ db: ctx.db, jsonl: file(jamMapLine()), dryRun: true })).toMatchObject({ read: 1, stored: 0, dryRun: true });
    expect(await ctx.db.select().from(schema.jamMaps)).toHaveLength(0);
  });

  it("a map never blocks the sync from deleting a withdrawn performance", async () => {
    await runJamMapImport({ db: ctx.db, jsonl: file(jamMapLine()) });
    await ctx.db.delete(schema.performances).where(eq(schema.performances.uniqueId, "p1"));
    expect(await ctx.db.select().from(schema.jamMaps)).toHaveLength(0);
  });

  it("the table has row-level security on, like every public table (docs/DEPLOY.md)", async () => {
    const res = (await ctx.db.execute(sql`select relrowsecurity from pg_class where relname = 'jam_maps'`)) as unknown as { rows: unknown[] };
    expect(res.rows).toEqual([{ relrowsecurity: true }]);
  });
});
