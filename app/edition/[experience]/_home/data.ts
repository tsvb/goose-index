import { getOverviewStats } from "@/lib/queries/stats";
import { getUpcomingShows, getOnThisDay, getTonightShows, getLastRunShows, type ShowSummary } from "@/lib/queries/shows";
import { getRunSongs, goneLongerThanEver, getUpcomingTour, type RunSongs, type GoneRow, type UpcomingTour } from "@/lib/queries/home";
import { catalogProfile, debutsByYear } from "@/lib/queries/songs";
import { dateParts, yearOf } from "@/lib/queries/format";
import { etToday, etYear } from "@/lib/today";
import { homeMoment, pickRun, debutReading, tourLine, type Moment, type DebutReading, type TourLine } from "@/lib/home";

/** Most songs the "gone longer than ever" reading lists on the home page. */
export const GONE_LINES = 8;

export type HomeData = {
  firstYear: string | null;
  moment: Moment;
  tonight: ShowSummary[];
  /** The next show still to come, if any. */
  next: ShowSummary | null;
  /** The line about the tour the next show opens, continues, or comes before. */
  tour: TourLine | null;
  upcoming: ShowSummary[];
  /** The last run, newest first: the nights at one venue the band played last. */
  run: ShowSummary[];
  runSongs: RunSongs;
  gone: GoneRow[];
  debuts: DebutReading | null;
  thisYear: number;
  /** Every played song's play count, most played first. */
  catalog: number[];
  onThisDay: ShowSummary[];
  /** "dec 16" */
  todayLabel: string;
};

/** Everything the home page reads, for all three editions: the data is one
 * answer, and only its layout differs by edition. */
export async function loadHome(): Promise<HomeData> {
  const today = etToday();
  const thisYear = etYear();
  const [stats, upcoming, onThisDay, tonight, lastShows, gone, byYear, profile, upcomingTour] = await Promise.all([
    getOverviewStats(),
    getUpcomingShows(4),
    getOnThisDay(),
    getTonightShows(),
    getLastRunShows(),
    goneLongerThanEver(),
    debutsByYear(),
    catalogProfile(),
    getUpcomingTour(),
  ]);
  const run = pickRun(lastShows);
  const runSongs = await getRunSongs(run.map((s) => s.showId));
  const next = upcoming[0] ?? null;

  // The debut reading is about the year of the last show played: in January,
  // before the first show, that is last year — whole, so it can be ranked.
  const year = run[0] ? yearOf(run[0].date) : null;
  const showsLeftInYear =
    year != null && (tonight.some((s) => yearOf(s.date) === year) || (next != null && yearOf(next.date) === year));
  const runDebutsInYear = year == null ? 0 : runSongs.debuts.filter((d) => {
    const show = run.find((s) => s.showId === d.showId);
    return show != null && yearOf(show.date) === year;
  }).length;
  const debuts = year == null ? null : debutReading({ byYear, year, thisYear, showsLeftInYear, runDebutsInYear, run });

  const dp = dateParts(today);
  return {
    firstYear: stats.firstDate ? stats.firstDate.slice(0, 4) : null,
    moment: homeMoment({ tonight, last: run[0] ?? null, next, today }),
    tonight,
    next,
    tour: tourLine(upcomingTour, next),
    upcoming,
    run,
    runSongs,
    gone,
    debuts,
    thisYear,
    catalog: profile.plays,
    onThisDay,
    todayLabel: `${dp.month.slice(0, 3).toLowerCase()} ${dp.day}`,
  };
}
