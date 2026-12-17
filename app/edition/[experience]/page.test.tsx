import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

type Show = {
  showId: number; date: string; order: number | null; venue: string | null; city: string | null;
  state: string | null; country: string | null; tour: string | null; tourId: number | null;
  songCount: number; hasNotes: boolean; artId?: string | null; venueId?: number | null;
};

const h = vi.hoisted(() => {
  const fresh = () => ({
    experience: "fancy" as "fancy" | "functional" | "minimal",
    firstDate: "2014-09-27" as string | null,
    tonight: [] as Show[],
    upcoming: [] as Show[],
    onThisDay: [] as Show[],
    lastShows: [] as Show[],
    runSongs: {
      debuts: [] as { showId: number; name: string; slug: string | null; gap: null }[],
      returns: [] as { showId: number; name: string; slug: string | null; gap: number }[],
    },
    gone: [] as { name: string; slug: string | null; plays: number; currentGap: number; longestBefore: number; lastPlayed: string }[],
    tour: null as null | {
      tourId: number; name: string; shows: number; played: number; firstDate: string; lastDate: string;
      nextCity: string | null; nextState: string | null; nextCountry: string | null;
    },
    byYear: [] as { year: number; count: number }[],
    plays: [] as number[],
  });
  return { fresh, d: fresh() };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh() {}, push() {} }),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("@/lib/experience.server", () => ({ getExperience: async () => h.d.experience }));
vi.mock("@/lib/queries/stats", () => ({
  getOverviewStats: async () => ({
    showsPlayed: 392, upcoming: 3, songs: 377, songsInCatalog: 636, venues: 191, performances: 8003,
    firstDate: h.d.firstDate, lastPlayedDate: "2026-12-12",
  }),
}));
vi.mock("@/lib/queries/shows", () => ({
  getUpcomingShows: async () => h.d.upcoming,
  getOnThisDay: async () => h.d.onThisDay,
  getTonightShows: async () => h.d.tonight,
  getLastRunShows: async () => h.d.lastShows,
}));
vi.mock("@/lib/queries/home", () => ({
  GONE_MIN_PLAYS: 20,
  getRunSongs: async () => h.d.runSongs,
  goneLongerThanEver: async () => h.d.gone,
  getUpcomingTour: async () => h.d.tour,
}));
vi.mock("@/lib/queries/songs", () => ({
  OVERDUE_MIN_PLAYS: 5,
  RARITY_MAX_PLAYS: 3,
  debutsByYear: async () => h.d.byYear,
  catalogProfile: async () => ({ plays: h.d.plays, shows: 392 }),
}));

import Home from "./page";

function show(o: Partial<Show> & { showId: number; date: string }): Show {
  return {
    order: 1, venue: "Jim Whelan Boardwalk Hall", city: "Atlantic City", state: "NJ", country: "USA",
    // tourId 1 is elgoose's "Not Part of a Tour": a real id with a null name.
    tour: null, tourId: 1, songCount: 0, hasNotes: false, venueId: 10, ...o,
  };
}

async function render() {
  return renderToStaticMarkup(await Home({}));
}

/** The page's text with tags stripped and whitespace collapsed, for reading copy. */
async function text() {
  return (await render())
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ");
}

const MOON = show({ showId: 40, date: "2027-01-20", venue: "Moon Palace", city: "Riviera Maya", state: null, country: "Mexico" });

beforeEach(() => {
  // Wednesday 12/16/2026, noon ET: four days after the Atlantic City run.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-16T17:00:00Z"));
  h.d = h.fresh();
  h.d.lastShows = [
    show({ showId: 32, date: "2026-12-12", songCount: 18 }),
    show({ showId: 31, date: "2026-12-11", songCount: 16 }),
    show({
      showId: 30, date: "2026-11-21", venue: "Blue Cross Arena", city: "Rochester", state: "NY", venueId: 11,
      tour: "Fall Tour 2026", tourId: 7, songCount: 17,
    }),
  ];
  h.d.upcoming = [
    MOON,
    show({ showId: 41, date: "2027-04-09", venue: "Ameris Bank Amphitheatre", city: "Alpharetta", state: "GA", tour: "Spring Tour 2027", tourId: 8 }),
  ];
  h.d.tour = {
    tourId: 8, name: "Spring Tour 2027", shows: 7, played: 0, firstDate: "2027-04-09", lastDate: "2027-04-18",
    nextCity: "Alpharetta", nextState: "GA", nextCountry: "USA",
  };
  h.d.runSongs = {
    debuts: [
      { showId: 31, name: "Digital Love", slug: "digital-love", gap: null },
      { showId: 32, name: "Enter Sandman", slug: "enter-sandman", gap: null },
    ],
    returns: [{ showId: 32, name: "Mini Mall Rap", slug: "mini-mall-rap", gap: 375 }],
  };
  h.d.gone = [
    { name: "Butterflies", slug: "butterflies", plays: 20, currentGap: 117, longestBefore: 39, lastPlayed: "2025-06-10" },
    { name: "Lead Up", slug: "lead-up", plays: 39, currentGap: 28, longestBefore: 20, lastPlayed: "2026-08-22" },
  ];
  h.d.byYear = [{ year: 2014, count: 42 }, { year: 2015, count: 19 }, { year: 2025, count: 27 }, { year: 2026, count: 18 }];
  h.d.plays = [300, 200, 100, 50, 20, 5, 3, 2, 1, 1, 1];
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Home: what's going on right now (3.0)", () => {
  it("leads with the calendar's state, computed from the dates", async () => {
    const html = await render();
    expect(html.match(/<h1/g)).toHaveLength(1);
    expect(html).toMatch(/<h2[^>]*>between tours · next show in 35 days<\/h2>/);
  });

  it("says what the site is for instead of listing what it holds", async () => {
    const t = await text();
    expect(t).toContain("Every Goose show since 2014: what they played, what’s gone missing, and what’s coming up.");
    // The figures row is gone: it set 377 "unique songs" against the 636 the
    // songs page lists, two different counts under one word.
    expect(t).not.toContain("unique songs");
    expect(t).not.toContain("shows played");
  });

  it("puts the next show's poster in the pack, with the days to it and the tour after", async () => {
    const html = await render();
    // Not now: the poster prints in slush, never sale.
    expect(html).toContain('class="yeti-tile yeti-poster"');
    expect(html).not.toContain("yeti-poster-now");
    expect(html).toContain('<span class="yeti-poster-city" style="--chars:7">Riviera Maya</span>');
    expect(html).toContain('<span class="yeti-poster-region">Mexico</span>');
    const t = await text();
    expect(t).toContain("next show · wed, jan 20, 2027");
    expect(t).toContain("Riviera Maya, Mexico · not part of a tour");
    expect(t).toContain("35 days from today");
    expect(t).toContain("After it, Spring Tour 2027 : 7 shows announced, apr 9–18, opening in Alpharetta, GA.");
    expect(html).toContain('href="/tours/8"');
    expect(html).toContain('href="/shows/2027-01-20"');
  });

  it("reads where it left off from the last run, with its returns and debuts", async () => {
    const t = await text();
    expect(t).toContain("Where it left off");
    expect(t).toContain("Two nights at Jim Whelan Boardwalk Hall, Atlantic City, NJ: 34 songs.");
    expect(t).toContain("sat, dec 12 18 songs · 1 debut");
    expect(t).toContain("Mini Mall Rap first in 375 shows");
    expect(t).toContain("2 debuts, of the year’s 18");
    // Rochester was a different room three weeks earlier: not part of the run.
    expect(t).not.toContain("Blue Cross Arena");
  });

  it("lists the songs gone longer than ever, and names the list it links to", async () => {
    const html = await render();
    const t = await text();
    expect(t).toContain("Which songs have been gone longer than ever?");
    expect(t).toContain("Originals played 20 or more times");
    expect(t).toContain("Butterflies");
    expect(t).toContain("longest before: 39");
    expect(html).toContain('aria-label="117 shows since its last play; its longest gap before this was 39"');
    expect(html).toMatch(/<a[^>]*href="\/stats\/current-gaps"[^>]*>most overdue →<\/a>/);
  });

  it("asks what the year debuted and ranks it only because no show is left in it", async () => {
    // The next show is in January: nothing is left in 2026.
    const t = await text();
    expect(t).toContain("What did 2026 debut?");
    expect(t).toContain("18 songs, the fewest of any year since 2014, and 2 of them in the last two nights.");
    expect(t).toContain("No show is scheduled before the year ends");
  });

  it("calls a year with shows left 'so far' and ranks nothing", async () => {
    h.d.upcoming = [show({ showId: 39, date: "2026-12-30", venue: "MSG", city: "New York", state: "NY" })];
    const t = await text();
    expect(t).toContain("What has 2026 debuted so far?");
    expect(t).toContain("18 songs so far");
    expect(t).not.toContain("fewest");
  });

  it("answers how much of the catalog carries the nights with the /stats hub's own split", async () => {
    const t = await text();
    expect(t).toContain("How much of the catalog carries the nights?");
    expect(t).toContain("2 songs are half of everything the band has played.");
  });

  it("holds the last show's poster when nothing is announced: the pack is never empty", async () => {
    h.d.upcoming = [];
    h.d.tour = null;
    const html = await render();
    const t = await text();
    expect(html).toMatch(/<h2[^>]*>no shows announced<\/h2>/);
    expect(html).toContain('class="yeti-tile yeti-poster"');
    expect(html).toContain('<span class="yeti-poster-city" style="--chars:8">Atlantic City</span>');
    expect(t).toContain("last show · sat, dec 12, 2026");
    expect(t).toContain("No upcoming shows are listed.");
    expect(t).not.toContain("days from today");
  });

  it("says on tour when the last show and the next share one", async () => {
    h.d.lastShows = [show({ showId: 30, date: "2026-12-15", tour: "Winter Tour", tourId: 9, songCount: 17 })];
    h.d.upcoming = [
      show({ showId: 41, date: "2026-12-17", venue: "The Anthem", city: "Washington", state: "DC", tour: "Winter Tour", tourId: 9 }),
    ];
    const html = await render();
    expect(html).toMatch(/<h2[^>]*>on tour · next show tomorrow<\/h2>/);
    expect(await text()).toContain("1 day from today");
  });
});

describe("Home Tonight", () => {
  it("hoists tonight's show into 3.0's blister pack, linking to the show page", async () => {
    h.d.tonight = [show({ showId: 99, date: "2026-12-16", venue: "Tonight Amphitheater", city: "Port Chester", state: "NY" })];
    const html = await render();
    expect(html).toMatch(/<h2[^>]*>tonight<\/h2>/);
    expect(html).toContain("tonight-pack");
    expect(html).toContain('class="yeti-tile yeti-poster yeti-poster-now"');
    expect(html).toContain('<span class="yeti-poster-city" style="--chars:7">Port Chester</span>');
    expect(html).toContain('<span class="yeti-label">Tonight</span>');
    expect(html).toContain('href="/shows/2026-12-16"');
    expect(html).toContain("the setlist will appear live");
    // Tonight is in the pack; where it left off is still the run before it.
    expect(await text()).toContain("Two nights at Jim Whelan Boardwalk Hall");
    expect(html).not.toContain("days from today");
  });

  it("renders no tonight entry when nothing is dated today", async () => {
    const html = await render();
    expect(html).not.toContain("tonight-pack");
    expect(html).not.toContain("the setlist will appear live");
  });

  it("2.0 marks tonight in the ledger", async () => {
    h.d.experience = "functional";
    h.d.tonight = [show({ showId: 99, date: "2026-12-16", venue: "Tonight Amphitheater" })];
    const html = await render();
    expect(html).toContain("tonight-entry");
    expect(html).toContain("the setlist will appear live");
  });

  it("1.0 gets a Tonight row instead of a banner", async () => {
    h.d.experience = "minimal";
    h.d.tonight = [show({ showId: 99, date: "2026-12-16", venue: "Tonight Amphitheater" })];
    const html = await render();
    expect(html).not.toContain("tonight-entry");
    expect(html).toContain("Tonight");
    expect(html).toContain('href="/shows/2026-12-16"');
    expect(html).toContain("the setlist will appear live");
  });
});

describe("Home in every edition", () => {
  for (const experience of ["fancy", "functional", "minimal"] as const) {
    it(`${experience} answers the same questions`, async () => {
      h.d.experience = experience;
      const t = await text();
      expect(t).toContain("what they played, what’s gone missing, and what’s coming up");
      expect(t).toContain("Where it left off");
      expect(t).toContain("Two nights at Jim Whelan Boardwalk Hall, Atlantic City, NJ: 34 songs.");
      expect(t).toContain("Which songs have been gone longer than ever?");
      expect(t).toContain("Butterflies");
      expect(t).toContain("What did 2026 debut?");
      expect(t).toContain("How much of the catalog carries the nights?");
      expect(t).toContain("Mini Mall Rap");
      expect(t).toContain("Spring Tour 2027");
      expect(t).not.toContain("unique songs");
    });
  }

  it("1.0 says the readings in words and tables", async () => {
    h.d.experience = "minimal";
    const t = await text();
    expect(t).toContain("Between tours · next show in 35 days");
    expect(t).toContain("Moon Palace , Riviera Maya, Mexico, Wednesday, January 20, 2027 (in 35 days)");
    // No total: these plays count a song once a night, the site's "songs
    // played" counts every performance, and one word can't carry both.
    expect(t).toContain("The top 2 songs account for half of all plays.");
    expect(t).toContain("No show is scheduled before the year ends.");
    // No chart here, so no dashed column to explain.
    expect(t).not.toContain("dashed column");
  });

  it("renders no card-grid markup anywhere on the page", async () => {
    const html = await render();
    expect(html).not.toMatch(/rounded-lg|surface-card|hover:-translate-y/);
  });
});

describe("Home covers (3.0)", () => {
  it("leads an on-this-day row with its Bandcamp cover, else the date tile", async () => {
    h.d.onThisDay = [
      show({ showId: 9, date: "2022-12-16", venue: "1STBANK Center", artId: "3912345678" }),
      show({ showId: 8, date: "2016-12-16", venue: "Garcia's" }),
    ];
    const html = await render();
    expect(html).toContain('src="https://f4.bcbits.com/img/a3912345678_7.jpg"');
    expect(html).toContain('alt=""');
    expect(html).toMatch(/<span class="yeti-tile-d">16<\/span>/);
    expect(html).toMatch(/<h2[^>]*>on this day · dec 16<\/h2>/);
  });

  it("never builds an image URL from an art id that isn't digits", async () => {
    h.d.lastShows = [show({ showId: 32, date: "2026-12-12", songCount: 18, artId: "1/../../evil" })];
    const html = await render();
    expect(html).not.toContain("<img");
  });

  it("keeps 2.0's rows free of covers", async () => {
    h.d.experience = "functional";
    h.d.onThisDay = [show({ showId: 9, date: "2022-12-16", venue: "1STBANK Center", artId: "3912345678" })];
    const html = await render();
    expect(html).not.toContain("bcbits.com");
    expect(html).not.toContain("yeti-tile");
  });
});
