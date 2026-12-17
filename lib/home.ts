import { dateParts, locationLine, ymd } from "@/lib/queries/format";
import type { ShowSummary } from "@/lib/queries/shows";
import type { UpcomingTour } from "@/lib/queries/home";

/*
 * The home page answers one question — what's going on with Goose right now?
 * — and these pure functions decide the answer: which state the calendar is
 * in, which nights were the last run, and the copy that has to be computed
 * because the nightly sync can change it (CLAUDE.md, copy rule 5).
 */

/** Whole days from `from` to `to`, both YYYY-MM-DD. */
export function daysBetween(from: string, to: string): number {
  const a = ymd(from);
  const b = ymd(to);
  return Math.round((Date.UTC(b.y, b.m - 1, b.d) - Date.UTC(a.y, a.m - 1, a.d)) / 86_400_000);
}

export type Moment =
  | { kind: "tonight" }
  | { kind: "on-tour"; days: number }
  | { kind: "between-tours"; days: number }
  | { kind: "nothing-announced" };

/**
 * Where the calendar stands. Tonight wins; otherwise the next show decides,
 * and it is "on tour" only when the last show and the next one are filed
 * under the same tour. A one-off between runs (a destination show, a
 * festival) is between tours, which is what it is.
 *
 * The test reads the tour's name, not just its id: elgoose files every
 * tourless show under one "Not Part of a Tour" pseudo-tour with a real id,
 * which a show summary carries as a null name (see shows.ts). Two tourless
 * shows share that id, and they are not a tour.
 */
export function homeMoment({
  tonight,
  last,
  next,
  today,
}: {
  tonight: ShowSummary[];
  last: ShowSummary | null;
  next: ShowSummary | null;
  today: string;
}): Moment {
  if (tonight.length > 0) return { kind: "tonight" };
  if (!next) return { kind: "nothing-announced" };
  const days = daysBetween(today, next.date);
  if (last && last.tour != null && last.tourId != null && last.tourId === next.tourId) return { kind: "on-tour", days };
  return { kind: "between-tours", days };
}

const inDays = (days: number) => (days === 1 ? "tomorrow" : `in ${days} days`);

/** The state as the section heading says it: lowercase chrome. */
export function momentTitle(m: Moment): string {
  switch (m.kind) {
    case "tonight":
      return "tonight";
    case "on-tour":
      return `on tour · next show ${inDays(m.days)}`;
    case "between-tours":
      return `between tours · next show ${inDays(m.days)}`;
    case "nothing-announced":
      return "no shows announced";
  }
}

/** Most nights a run is read across: past this it is a residency, and the
 * home page is not the place to list it. */
const RUN_MAX = 6;
/** Nights at one room count as one run when no more than this many days
 * separate them (a Friday and a Sunday, with the Saturday off). */
const RUN_MAX_DAYS_APART = 2;

/**
 * The last run: the newest past show and the ones just before it at the same
 * venue, a couple of days apart at most. `rows` is newest first; so is the
 * run. A show with no known venue is a run of one.
 */
export function pickRun<T extends ShowSummary & { venueId: number | null }>(rows: T[]): T[] {
  const first = rows[0];
  if (!first) return [];
  const run = [first];
  for (const row of rows.slice(1)) {
    const prev = run[run.length - 1];
    if (run.length >= RUN_MAX) break;
    if (first.venueId == null || row.venueId !== first.venueId) break;
    if (daysBetween(row.date, prev.date) > RUN_MAX_DAYS_APART) break;
    run.push(row);
  }
  return run;
}

const WORDS = ["zero", "one", "two", "three", "four", "five", "six"];
const word = (n: number) => WORDS[n] ?? String(n);
const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

/** "nights" when every show in the run is its own date, else "shows" (a
 * matinee and an evening are two shows on one night). */
function runUnit(run: ShowSummary[]): string {
  return new Set(run.map((s) => s.date)).size === run.length ? "nights" : "shows";
}

/** How a run is named in a sentence: "the last two nights", "the last show". */
export function runPhrase(run: ShowSummary[]): string {
  return run.length === 1 ? "the last show" : `the last ${word(run.length)} ${runUnit(run)}`;
}

/** "Two nights at Jim Whelan Boardwalk Hall, Atlantic City, NJ: 34 songs." —
 * the songs are every song played across the run, so they add up the rows'
 * own counts. A run with nothing logged says so instead of "0 songs". */
export function runSummary(run: ShowSummary[]): string {
  const first = run[0];
  if (!first) return "";
  const venue = first.venue ?? "an unknown venue";
  const loc = locationLine(first.city, first.state, first.country);
  const where = loc ? `${venue}, ${loc}` : venue;
  const lead = run.length === 1 ? where : `${capital(word(run.length))} ${runUnit(run)} at ${where}`;
  const songs = run.reduce((n, s) => n + s.songCount, 0);
  return songs > 0 ? `${lead}: ${count(songs, "song")}.` : `${lead}: no setlist on file.`;
}

/** "wed, jan 20, 2027" */
export function shortDay(iso: string): string {
  const dp = dateParts(iso);
  return `${dp.weekday.slice(0, 3).toLowerCase()}, ${dp.month.slice(0, 3).toLowerCase()} ${dp.day}, ${dp.year}`;
}

/** "nov 21" */
export function monthDay(iso: string): string {
  const dp = dateParts(iso);
  return `${dp.month.slice(0, 3).toLowerCase()} ${dp.day}`;
}

/** "apr 9–18", "mar 28 – apr 18", "dec 30, 2026 – jan 2, 2027". */
export function dateRange(from: string, to: string): string {
  const a = dateParts(from);
  const b = dateParts(to);
  const am = a.month.slice(0, 3).toLowerCase();
  const bm = b.month.slice(0, 3).toLowerCase();
  if (from === to) return `${am} ${a.day}`;
  if (a.year !== b.year) return `${am} ${a.day}, ${a.year} – ${bm} ${b.day}, ${b.year}`;
  if (am === bm) return `${am} ${a.day}–${b.day}`;
  return `${am} ${a.day} – ${bm} ${b.day}`;
}

export type TourLine = { before: string; tour: { name: string; tourId: number }; after: string };

/**
 * The line under the next show about the tour it opens, continues, or comes
 * before. Split around the tour's name so each edition can link it. Null when
 * no announced show is on a tour.
 */
export function tourLine(tour: UpcomingTour | null, next: ShowSummary | null): TourLine | null {
  if (!tour || !next) return null;
  const name = { name: tour.name, tourId: tour.tourId };
  const range = dateRange(tour.firstDate, tour.lastDate);
  const toGo = tour.shows - tour.played;
  if (next.tourId === tour.tourId) {
    if (tour.played === 0) {
      return { before: "It opens ", tour: name, after: `: ${count(tour.shows, "show")} announced, ${range}.` };
    }
    return {
      before: "",
      tour: name,
      after: `: ${tour.played} of ${count(tour.shows, "show")} played; the last is ${monthDay(tour.lastDate)}.`,
    };
  }
  const opening = locationLine(tour.nextCity, tour.nextState, tour.nextCountry);
  if (tour.played === 0) {
    return {
      before: "After it, ",
      tour: name,
      after: `: ${count(tour.shows, "show")} announced, ${range}${opening ? `, opening in ${opening}` : ""}.`,
    };
  }
  return { before: "After it, ", tour: name, after: `: ${count(toGo, "more show")} announced; the last is ${monthDay(tour.lastDate)}.` };
}

export type DebutReading = {
  /** The year the reading is about: the year of the last show played. */
  year: number;
  /** True once no show is left in that year, so it can be ranked against
   *  whole years. Until then it is "so far" and ranks against nothing. */
  done: boolean;
  /** Debuts per year through `year`, for the columns. */
  byYear: { year: number; count: number }[];
  heading: string;
  /** The claim: how many, ranked when the year is whole, and the run's share. */
  sentence: string;
  /** Said after the claim where a chart draws the year (2.0, 3.0). */
  chartNote: string | null;
  /** Said after the claim where there is no chart (1.0). */
  textNote: string | null;
};

/**
 * What the year debuted, said only as far as the data supports. A year still
 * running is "so far" and is never called the fewest or the most: a partial
 * year ranked against whole ones would be a claim the calendar refutes
 * (copy rules 2 and 3). Years with no debuts at all are left out of the
 * ranking — the zero-fill marks years with no shows, not slow years.
 */
export function debutReading({
  byYear,
  year,
  thisYear,
  showsLeftInYear,
  runDebutsInYear,
  run,
}: {
  byYear: { year: number; count: number }[];
  year: number;
  thisYear: number;
  showsLeftInYear: boolean;
  runDebutsInYear: number;
  run: ShowSummary[];
}): DebutReading {
  const through = byYear.filter((y) => y.year <= year);
  const n = through.find((y) => y.year === year)?.count ?? 0;
  const done = year < thisYear || !showsLeftInYear;
  const heading = done ? `What did ${year} debut?` : `What has ${year} debuted so far?`;

  const running = year === thisYear;
  const noneLeft = "No show is scheduled before the year ends";
  const chartNote = !running ? null : done ? `${noneLeft}; the dashed column is the year still running.` : "The dashed column is the year still running.";
  const textNote = running && done ? `${noneLeft}.` : null;
  const reading = (sentence: string): DebutReading => ({ year, done, byYear: through, heading, sentence, chartNote, textNote });

  if (n === 0) return reading(done ? `No debuts in ${year}.` : `None so far in ${year}.`);

  const parts = [`${count(n, "song")}${done ? "" : " so far"}`];
  if (done) {
    const prior = through.filter((y) => y.year < year && y.count > 0);
    if (prior.length > 0) {
      const since = prior[0].year;
      const min = Math.min(...prior.map((y) => y.count));
      const max = Math.max(...prior.map((y) => y.count));
      if (n < min) parts.push(`the fewest of any year since ${since}`);
      else if (n === min) parts.push(`tied for the fewest of any year since ${since}`);
      else if (n > max) parts.push(`the most of any year since ${since}`);
      else if (n === max) parts.push(`tied for the most of any year since ${since}`);
    }
  }
  if (runDebutsInYear > 0) {
    const share = `${runDebutsInYear === n ? (n === 1 ? "it" : "all of them") : `${runDebutsInYear} of them`} in ${runPhrase(run)}`;
    parts.push(parts.length > 1 ? `and ${share}` : share);
  }
  return reading(`${parts.join(", ")}.`);
}
