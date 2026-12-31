import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { sql } from "drizzle-orm";
import { makeTestDb } from "@/db/testing";
import * as schema from "@/db/schema";
import { runJamMapImport } from "@/lib/jam-maps/run";
import { jamMapLine } from "@/lib/jam-maps/fixture";

let _testDb: Awaited<ReturnType<typeof makeTestDb>>["db"] | null = null;
vi.mock("@/db/client", () => ({
  db: new Proxy({} as Record<string | symbol, unknown>, {
    get(_t, prop) {
      if (!_testDb) throw new Error("Test db not initialized");
      const real = _testDb as unknown as Record<string | symbol, unknown>;
      const val = real[prop];
      return typeof val === "function" ? val.bind(real) : val;
    },
  }),
}));

const ctx = await makeTestDb();
_testDb = ctx.db;
afterAll(() => ctx.close());

const { getShowJamMaps, getSongJamStarts, getDateJamMaps } = await import("./jam-maps");
const { GET } = await import("@/app/api/jam-maps/[date]/route");

const withJam = (over: Record<string, unknown>) => ({ ...jamMapLine().jam, ...over });

beforeAll(async () => {
  await ctx.db.insert(schema.artists).values({ artistId: 1, name: "Goose" });
  await ctx.db.insert(schema.songs).values([{ songId: 1, name: "Arcadia" }, { songId: 2, name: "Yeti" }]);
  await ctx.db.insert(schema.shows).values([
    { showId: 10, showDate: "2026-04-22", artistId: 1, showOrder: 1 },
    { showId: 11, showDate: "2026-04-22", artistId: 1, showOrder: 2 },
    { showId: 12, showDate: "2026-04-23", artistId: 1, showOrder: 1 },
  ]);
  const perf = (uniqueId: string, showId: number, songId: number, setNumber: string, position: number, setType = "Set") =>
    ({ uniqueId, showId, songId, setType, setNumber, position });
  await ctx.db.insert(schema.performances).values([
    perf("best", 10, 1, "2", 4), perf("tie", 10, 2, "1", 1), perf("low", 10, 2, "1", 2), perf("none", 10, 2, "1", 3),
    perf("thin", 10, 1, "e", 5, "Encore"), perf("late", 11, 1, "1", 1), perf("bare", 12, 1, "1", 1),
  ]);
  const summary = await runJamMapImport({
    db: ctx.db,
    jsonl: [
      jamMapLine({ uniqueId: "best", jam: null, changes: [] }, { id: "a" }),
      jamMapLine({ uniqueId: "best", jam: withJam({ confidence: 0.6 }) }, { id: "b" }),
      jamMapLine({ uniqueId: "best", jam: withJam({ confidence: 0.9, startSec: 41 }) }, { id: "c" }),
      jamMapLine({ uniqueId: "tie" }, { id: "a" }),
      jamMapLine({ uniqueId: "tie", durationSec: 100.5, energy: Array(101).fill(5) }, { id: "b" }),
      jamMapLine({ uniqueId: "low", jam: withJam({ confidence: 0.49 }) }),
      jamMapLine({ uniqueId: "none", jam: null, changes: [] }),
      jamMapLine({ uniqueId: "thin", versionsCompared: 1 }),
      jamMapLine({ uniqueId: "late", jam: withJam({ confidence: 0.5 }) }),
    ].map((m) => JSON.stringify(m)).join("\n"),
  });
  expect(summary.rejected).toEqual([]);
});

describe("getShowJamMaps", () => {
  it("takes the most confident recording, ties to the longer one", async () => {
    const byId = new Map((await getShowJamMaps(10)).map((m) => [m.uniqueId, m]));
    expect(byId.get("best")?.jam).toMatchObject({ startSec: 41, confidence: 0.9 });
    expect(byId.get("tie")?.durationSec).toBe(100.5);
  });

  it("withholds everything that places a jam below the floor, and says how sure it was", async () => {
    const low = (await getShowJamMaps(10)).find((m) => m.uniqueId === "low")!;
    expect(low.jam).toBeNull();
    expect(low.changes).toEqual([]);
    expect(low.withheldConfidence).toBe(0.49);
    expect(low.energy).toHaveLength(100);
  });

  it("tells 'no jam found' apart from 'withheld'", async () => {
    const none = (await getShowJamMaps(10)).find((m) => m.uniqueId === "none")!;
    expect(none).toMatchObject({ jam: null, withheldConfidence: null });
  });

  it("leaves out a map that compared fewer than two versions, and other shows' maps", async () => {
    expect((await getShowJamMaps(10)).map((m) => m.uniqueId).sort()).toEqual(["best", "low", "none", "tie"]);
    expect(await getShowJamMaps(12)).toEqual([]);
  });
});

describe("getSongJamStarts", () => {
  it("lists placed starts only, one per performance, the floor itself included", async () => {
    const starts = await getSongJamStarts(1);
    expect(starts.map((s) => s.uniqueId).sort()).toEqual(["best", "late"]);
    expect((await getSongJamStarts(2)).map((s) => s.uniqueId)).toEqual(["tie"]);
  });
});

describe("GET /api/jam-maps/<date>", () => {
  const get = async (date: string) => {
    const res = await GET(new Request("http://x"), { params: Promise.resolve({ date }) });
    return { status: res.status, body: await res.json() };
  };

  it("answers the contract's shape, in show and setlist order, at or above the floor, thin comparisons left out", async () => {
    const { status, body } = await get("2026-04-22");
    expect(status).toBe(200);
    expect(body.date).toBe("2026-04-22");
    expect(body.maps.map((m: { order: number; set: string; position: number }) => [m.order, m.set, m.position]))
      .toEqual([[1, "1", 1], [1, "2", 4], [2, "1", 1]]); // no encore: it compared one version, and the pages hide it;
    expect(body.maps[1]).toEqual({
      song: "Arcadia", set: "2", position: 4, order: 1, durationSec: 99.5,
      jamStartSec: 41, low: 36, high: 47, confidence: 0.9, peakSec: 70, returnSec: 90,
      versionsCompared: 41, engine: "ear-0.1.0", recordingUrl: "https://archive.org/details/goose2026-04-22.a",
    });
  });

  it("answers 200 with no maps for a date that has none", async () => {
    expect(await get("2026-04-23")).toEqual({ status: 200, body: { date: "2026-04-23", maps: [] } });
    expect(await get("1999-01-01")).toEqual({ status: 200, body: { date: "1999-01-01", maps: [] } });
  });

  it("answers 400 for a date that isn't one", async () => {
    for (const d of ["2026-4-2", "junk", "2026-02-30", "2026-13-01", "0000-01-01", "2026-04-22x"]) {
      expect((await get(d)).status, d).toBe(400);
    }
  });
});

// Last: it drops the table.
describe("before the migration has run (a preview on the production database)", () => {
  it("pages read no maps; no other database error is swallowed", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    await ctx.db.execute(sql`alter table jam_maps rename column energy to energy_x`);
    await expect(getShowJamMaps(10)).rejects.toThrow();
    await ctx.db.execute(sql`drop table jam_maps`);
    expect(await getShowJamMaps(10)).toEqual([]);
    expect(await getSongJamStarts(1)).toEqual([]);
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});
