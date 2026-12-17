import { describe, it, expect, beforeAll, afterAll, vi } from "vitest";
import { makeTestDb } from "@/db/testing";
import { upsertArtists, upsertVenues, upsertTours, upsertSongs, upsertShows, upsertPerformances } from "@/db/repository";

// Redirect the module-level `db` the queries use to a PGlite test db.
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

const { getRunSongs, goneLongerThanEver, getUpcomingTour, GONE_MIN_PLAYS } = await import("./home");
const { getLastRunShows } = await import("./shows");
const { pickRun } = await import("@/lib/home");

// Wednesday 12/16/2026, noon ET.
const NOW = new Date("2026-12-16T17:00:00Z");

const SONG = {
  gone: 801, // played shows 1–20, then not since: gone longer than ever
  fickle: 802, // played shows 1–19 and 31: its longest gap is behind it
  rare: 803, // 5 plays: too few to say "longer than ever"
  jam: 804, // an original by elgoose's tag, not a song
  cover: 805, // not an original
  bustout: 806, // shows 1–3, then back at show 32 after 28 shows
  newSong: 807, // debuts at show 31
  newerSong: 808, // debuts at show 32
};

function perf(showId: number, songId: number, position: number) {
  return {
    uniqueId: `u-${showId}-${songId}`, showId, songId, setType: "Set", setNumber: "1", position, trackTime: null,
    transition: null, transitionId: null, isJamchart: false, jamchartNotes: null,
    isReprise: false, isJam: false, isVerified: true, footnote: null,
  };
}

function showRow(showId: number, showDate: string, venueId: number, tourId: number | null) {
  return {
    showId, showDate, artistId: 1, venueId, tourId, title: null, permalink: `p${showId}`,
    showOrder: 1, notes: null, createdAt: null, updatedAt: null,
  };
}

const range = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => from + i);

beforeAll(async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);

  await upsertArtists(ctx.db, [{ artistId: 1, name: "Goose" }]);
  await upsertVenues(ctx.db, [
    { venueId: 1, name: "The Cap", slug: "cap", city: "Port Chester", state: "NY", country: "USA", zip: null, capacity: 1800 },
    { venueId: 2, name: "Boardwalk Hall", slug: "bh", city: "Atlantic City", state: "NJ", country: "USA", zip: null, capacity: 10000 },
    { venueId: 3, name: "Moon Palace", slug: "mp", city: "Riviera Maya", state: null, country: "Mexico", zip: null, capacity: null },
    { venueId: 4, name: "Ameris Bank Amphitheatre", slug: "aba", city: "Alpharetta", state: "GA", country: "USA", zip: null, capacity: 12000 },
  ]);
  await upsertTours(ctx.db, [
    { tourId: 7, name: "Winter Tour 2026", year: 2026 },
    { tourId: 8, name: "Spring Tour 2027", year: 2027 },
    { tourId: 9, name: "Not Part of a Tour", year: null },
  ]);
  await upsertSongs(ctx.db, [
    { songId: SONG.gone, name: "Gone Song", slug: "gone-song", isOriginal: true, originalArtist: null },
    { songId: SONG.fickle, name: "Fickle", slug: "fickle", isOriginal: true, originalArtist: null },
    { songId: SONG.rare, name: "Rare Original", slug: "rare-original", isOriginal: true, originalArtist: null },
    { songId: SONG.jam, name: "Jam", slug: "jam", isOriginal: true, originalArtist: null },
    { songId: SONG.cover, name: "A Cover", slug: "a-cover", isOriginal: false, originalArtist: "Someone" },
    { songId: SONG.bustout, name: "Bustout", slug: "bustout", isOriginal: true, originalArtist: null },
    { songId: SONG.newSong, name: "New Song", slug: "new-song", isOriginal: true, originalArtist: null },
    { songId: SONG.newerSong, name: "Newer Song", slug: "newer-song", isOriginal: true, originalArtist: null },
  ]);
  await upsertShows(ctx.db, [
    // 30 nights in January on a tour, then two nights in Atlantic City off one.
    ...range(1, 30).map((id) => showRow(id, `2026-01-${String(id).padStart(2, "0")}`, 1, 7)),
    showRow(31, "2026-12-11", 2, 9),
    showRow(32, "2026-12-12", 2, 9),
    // Tonight, nothing logged yet.
    showRow(33, "2026-12-16", 2, 9),
    // To come: a one-off, then a tour.
    showRow(40, "2027-01-20", 3, 9),
    showRow(41, "2027-04-09", 4, 8),
    showRow(42, "2027-04-10", 4, 8),
  ]);
  await upsertPerformances(ctx.db, [
    ...range(1, GONE_MIN_PLAYS).map((s) => perf(s, SONG.gone, 1)),
    ...[...range(1, 19), 31].map((s) => perf(s, SONG.fickle, 2)),
    ...range(1, 5).map((s) => perf(s, SONG.rare, 3)),
    ...range(1, GONE_MIN_PLAYS).map((s) => perf(s, SONG.jam, 4)),
    // The cover is in every January setlist, so each of those shows counts as
    // a show gone by.
    ...range(1, 30).map((s) => perf(s, SONG.cover, 5)),
    ...[1, 2, 3, 32].map((s) => perf(s, SONG.bustout, 6)),
    perf(31, SONG.newSong, 1),
    perf(32, SONG.newerSong, 1),
  ]);
});

afterAll(() => {
  vi.useRealTimers();
  return ctx.close();
});

describe("getLastRunShows + pickRun", () => {
  it("leaves tonight out and groups the two nights at one venue", async () => {
    const rows = await getLastRunShows();
    expect(rows[0].showId).toBe(32);
    expect(rows.map((r) => r.showId)).not.toContain(33);
    expect(pickRun(rows).map((r) => r.showId)).toEqual([32, 31]);
  });
});

describe("getRunSongs", () => {
  it("finds the run's debuts in play order and its long-gap returns", async () => {
    const { debuts, returns } = await getRunSongs([32, 31]);
    expect(debuts.map((d) => [d.name, d.showId])).toEqual([["New Song", 31], ["Newer Song", 32]]);
    // Bustout: shows 4–31 went by without it.
    expect(returns).toEqual([{ showId: 32, name: "Bustout", slug: "bustout", gap: 28 }]);
    // Fickle came back after 11 shows: under the 15-show floor, so no return.
    expect(returns.map((r) => r.name)).not.toContain("Fickle");
  });

  it("is empty for no shows", async () => {
    expect(await getRunSongs([])).toEqual({ debuts: [], returns: [] });
  });
});

describe("goneLongerThanEver", () => {
  it("lists originals with enough plays whose current gap beats every gap before it", async () => {
    const rows = await goneLongerThanEver();
    expect(rows).toEqual([
      { name: "Gone Song", slug: "gone-song", plays: GONE_MIN_PLAYS, currentGap: 12, longestBefore: 0, lastPlayed: "2026-01-20" },
    ]);
  });

  it("leaves out thin samples, jams, covers, and songs whose longest gap is behind them", async () => {
    const names = (await goneLongerThanEver()).map((r) => r.name);
    for (const n of ["Rare Original", "Jam", "A Cover", "Fickle"]) expect(names).not.toContain(n);
  });
});

describe("getUpcomingTour", () => {
  it("skips the tourless one-off and reads the tour after it", async () => {
    expect(await getUpcomingTour()).toEqual({
      tourId: 8, name: "Spring Tour 2027", shows: 2, played: 0,
      firstDate: "2027-04-09", lastDate: "2027-04-10",
      nextCity: "Alpharetta", nextState: "GA", nextCountry: "USA",
    });
  });
});
