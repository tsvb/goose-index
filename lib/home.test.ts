import { describe, it, expect } from "vitest";
import {
  daysBetween,
  homeMoment,
  momentTitle,
  pickRun,
  runSummary,
  runPhrase,
  dateRange,
  tourLine,
  debutReading,
} from "./home";
import type { ShowSummary } from "@/lib/queries/shows";
import type { UpcomingTour } from "@/lib/queries/home";

function show(over: Partial<ShowSummary & { venueId: number | null }> & { date: string }) {
  return {
    showId: 1, order: 1, venue: "Jim Whelan Boardwalk Hall", city: "Atlantic City", state: "NJ", country: "USA",
    tour: null, tourId: null, songCount: 0, hasNotes: false, venueId: 10,
    ...over,
  };
}

describe("daysBetween", () => {
  it("counts calendar days, across months and a leap day", () => {
    expect(daysBetween("2026-12-16", "2027-01-20")).toBe(35);
    expect(daysBetween("2028-02-28", "2028-03-01")).toBe(2);
    expect(daysBetween("2026-12-16", "2026-12-16")).toBe(0);
  });
});

describe("homeMoment", () => {
  const today = "2026-12-16";
  it("is tonight whenever a show is dated today", () => {
    const m = homeMoment({ tonight: [show({ date: today })], last: null, next: null, today });
    expect(m).toEqual({ kind: "tonight" });
    expect(momentTitle(m)).toBe("tonight");
  });

  it("is between tours when the next show isn't on the last show's tour", () => {
    const m = homeMoment({
      tonight: [],
      last: show({ date: "2026-12-12" }),
      next: show({ date: "2027-01-20" }),
      today,
    });
    expect(m).toEqual({ kind: "between-tours", days: 35 });
    expect(momentTitle(m)).toBe("between tours · next show in 35 days");
  });

  it("is on tour when the last show and the next share a tour", () => {
    const m = homeMoment({
      tonight: [],
      last: show({ date: "2026-11-15", tour: "Fall Tour 2026", tourId: 7 }),
      next: show({ date: "2026-11-17", tour: "Fall Tour 2026", tourId: 7 }),
      today: "2026-11-16",
    });
    expect(momentTitle(m)).toBe("on tour · next show tomorrow");
  });

  it("never calls two tourless shows a tour, though elgoose files both under one id", () => {
    // "Not Part of a Tour" has a real tour id; a summary carries it with a null name.
    const m = homeMoment({
      tonight: [],
      last: show({ date: "2026-12-12", tour: null, tourId: 1 }),
      next: show({ date: "2027-01-20", tour: null, tourId: 1 }),
      today,
    });
    expect(m.kind).toBe("between-tours");
  });

  it("is between tours when one tour ends and another is next", () => {
    const m = homeMoment({
      tonight: [],
      last: show({ date: "2026-11-21", tour: "Fall Tour 2026", tourId: 7 }),
      next: show({ date: "2027-04-09", tour: "Spring Tour 2027", tourId: 8 }),
      today: "2026-11-25",
    });
    expect(m.kind).toBe("between-tours");
  });

  it("says so when nothing is announced", () => {
    const m = homeMoment({ tonight: [], last: show({ date: "2026-12-12" }), next: null, today });
    expect(momentTitle(m)).toBe("no shows announced");
  });
});

describe("pickRun", () => {
  it("groups the nights at one venue, newest first", () => {
    const rows = [
      show({ showId: 3, date: "2026-12-12" }),
      show({ showId: 2, date: "2026-12-11" }),
      show({ showId: 1, date: "2026-11-21", venueId: 99, venue: "Blue Cross Arena" }),
    ];
    expect(pickRun(rows).map((s) => s.showId)).toEqual([3, 2]);
  });

  it("allows a night off inside a run but not a week", () => {
    expect(pickRun([show({ showId: 2, date: "2026-12-13" }), show({ showId: 1, date: "2026-12-11" })])).toHaveLength(2);
    expect(pickRun([show({ showId: 2, date: "2026-12-18" }), show({ showId: 1, date: "2026-12-11" })])).toHaveLength(1);
  });

  it("never joins shows whose venue is unknown", () => {
    const rows = [show({ showId: 2, date: "2026-12-12", venueId: null }), show({ showId: 1, date: "2026-12-11", venueId: null })];
    expect(pickRun(rows)).toHaveLength(1);
  });

  it("is empty with no past shows", () => {
    expect(pickRun([])).toEqual([]);
  });
});

describe("runSummary", () => {
  it("names the nights, the room, and the songs across them", () => {
    const run = [show({ date: "2026-12-12", songCount: 18 }), show({ date: "2026-12-11", songCount: 16 })];
    expect(runSummary(run)).toBe("Two nights at Jim Whelan Boardwalk Hall, Atlantic City, NJ: 34 songs.");
    expect(runPhrase(run)).toBe("the last two nights");
  });

  it("calls two shows on one date shows, not nights", () => {
    const run = [show({ date: "2026-12-12", songCount: 9 }), show({ date: "2026-12-12", songCount: 8 })];
    expect(runSummary(run)).toMatch(/^Two shows at /);
  });

  it("says a run with nothing logged has no setlist, not zero songs", () => {
    expect(runSummary([show({ date: "2026-12-12" })])).toBe(
      "Jim Whelan Boardwalk Hall, Atlantic City, NJ: no setlist on file.",
    );
    expect(runPhrase([show({ date: "2026-12-12" })])).toBe("the last show");
  });
});

describe("dateRange", () => {
  it("shortens what the two ends share", () => {
    expect(dateRange("2027-04-09", "2027-04-18")).toBe("apr 9–18");
    expect(dateRange("2027-03-28", "2027-04-18")).toBe("mar 28 – apr 18");
    expect(dateRange("2026-12-30", "2027-01-02")).toBe("dec 30, 2026 – jan 2, 2027");
    expect(dateRange("2027-04-09", "2027-04-09")).toBe("apr 9");
  });
});

describe("tourLine", () => {
  const spring: UpcomingTour = {
    tourId: 8, name: "Spring Tour 2027", shows: 7, played: 0,
    firstDate: "2027-04-09", lastDate: "2027-04-18",
    nextCity: "Alpharetta", nextState: "GA", nextCountry: "USA",
  };
  const line = (l: ReturnType<typeof tourLine>) => (l ? `${l.before}${l.tour.name}${l.after}` : null);

  it("names the tour that comes after a one-off", () => {
    expect(line(tourLine(spring, show({ date: "2027-01-20" })))).toBe(
      "After it, Spring Tour 2027: 7 shows announced, apr 9–18, opening in Alpharetta, GA.",
    );
  });

  it("says the next show opens a tour when it does", () => {
    expect(line(tourLine(spring, show({ date: "2027-04-09", tourId: 8 })))).toBe(
      "It opens Spring Tour 2027: 7 shows announced, apr 9–18.",
    );
  });

  it("counts what's played of a tour under way", () => {
    const fall = { ...spring, name: "Fall Tour 2026", played: 14, shows: 20, lastDate: "2026-11-21" };
    expect(line(tourLine(fall, show({ date: "2026-11-17", tourId: 8 })))).toBe(
      "Fall Tour 2026: 14 of 20 shows played; the last is nov 21.",
    );
  });

  it("is nothing without a tour or a next show", () => {
    expect(tourLine(null, show({ date: "2027-01-20" }))).toBeNull();
    expect(tourLine(spring, null)).toBeNull();
  });
});

describe("debutReading", () => {
  const byYear = [
    { year: 2014, count: 42 }, { year: 2015, count: 19 }, { year: 2016, count: 31 },
    { year: 2025, count: 27 }, { year: 2026, count: 18 },
  ];
  const run = [show({ date: "2026-12-12" }), show({ date: "2026-12-11" })];

  it("ranks the year once no show is left in it", () => {
    const r = debutReading({ byYear, year: 2026, thisYear: 2026, showsLeftInYear: false, runDebutsInYear: 8, run });
    expect(r.heading).toBe("What did 2026 debut?");
    expect(r.sentence).toBe("18 songs, the fewest of any year since 2014, and 8 of them in the last two nights.");
    expect(r.chartNote).toBe("No show is scheduled before the year ends; the dashed column is the year still running.");
    expect(r.textNote).toBe("No show is scheduled before the year ends.");
  });

  it("never ranks a year with shows still to come", () => {
    const r = debutReading({ byYear, year: 2026, thisYear: 2026, showsLeftInYear: true, runDebutsInYear: 8, run });
    expect(r.heading).toBe("What has 2026 debuted so far?");
    expect(r.sentence).toBe("18 songs so far, 8 of them in the last two nights.");
    expect(r.chartNote).toBe("The dashed column is the year still running.");
    expect(r.textNote).toBeNull();
    expect(r.sentence).not.toMatch(/fewest|most/);
  });

  it("reads last year whole once the calendar turns, and draws no running column for it", () => {
    const r = debutReading({
      byYear: [...byYear, { year: 2027, count: 0 }], year: 2026, thisYear: 2027,
      showsLeftInYear: false, runDebutsInYear: 0, run,
    });
    expect(r.byYear.map((y) => y.year)).not.toContain(2027);
    expect(r.sentence).toBe("18 songs, the fewest of any year since 2014.");
    expect(r.chartNote).toBeNull();
  });

  it("leaves years with no debuts out of the ranking", () => {
    const r = debutReading({
      byYear: [{ year: 2019, count: 30 }, { year: 2020, count: 0 }, { year: 2021, count: 12 }],
      year: 2021, thisYear: 2022, showsLeftInYear: false, runDebutsInYear: 0, run,
    });
    expect(r.sentence).toBe("12 songs, the fewest of any year since 2019.");
  });

  it("makes no ranking claim from the middle of the pack", () => {
    const r = debutReading({
      byYear: [{ year: 2019, count: 30 }, { year: 2020, count: 10 }, { year: 2021, count: 20 }],
      year: 2021, thisYear: 2022, showsLeftInYear: false, runDebutsInYear: 0, run,
    });
    expect(r.sentence).toBe("20 songs.");
  });

  it("says when the whole year's debuts came in the last run", () => {
    const r = debutReading({
      byYear: [{ year: 2026, count: 3 }], year: 2026, thisYear: 2026,
      showsLeftInYear: true, runDebutsInYear: 3, run,
    });
    expect(r.sentence).toMatch(/^3 songs so far, all of them in the last two nights\./);
  });

  it("says none rather than zero songs", () => {
    const r = debutReading({
      byYear: [{ year: 2027, count: 0 }], year: 2027, thisYear: 2027,
      showsLeftInYear: true, runDebutsInYear: 0, run,
    });
    expect(r.sentence).toBe("None so far in 2027.");
  });
});
