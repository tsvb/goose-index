import { db } from "@/db/client";
import { shows, venues, tours } from "@/db/schema";
import { and, asc, desc, eq, sql } from "drizzle-orm";
import { escapeLike, searchTerm } from "@/lib/util";
import { today, etYear } from "./today";
import { cachedQuery } from "./cache";

export type YearRow = { year: number; shows: number; songs: number };

export async function listYears(): Promise<YearRow[]> {
  return cachedQuery("listYears", [], async () => {
    const rows = await db
      .select({
        year: sql<number>`extract(year from ${shows.showDate})::int`,
        shows: sql<number>`count(*)::int`,
        // Sum the per-show performance counts. Written as raw `shows.show_id`:
        // drizzle renders `${shows.showId}` unqualified ("show_id") in select
        // fields, which would bind to the subquery's own table instead of the
        // outer show and count every performance for every year.
        songs: sql<number>`sum((select count(*) from performances p where p.show_id = shows.show_id))::int`,
      })
      .from(shows)
      .where(sql`${shows.showDate} <= ${today()}`)
      .groupBy(sql`extract(year from ${shows.showDate})`)
      .orderBy(sql`extract(year from ${shows.showDate}) desc`);
    return rows;
  }, { varyByToday: true });
}

export type TourRow = {
  tourId: number;
  name: string;
  year: number | null;
  shows: number;
  start: string | null;
  end: string | null;
};

export async function listTours(): Promise<TourRow[]> {
  return cachedQuery("listTours", [], () =>
  db
    .select({
      tourId: tours.tourId,
      name: tours.name,
      year: tours.year,
      shows: sql<number>`count(${shows.showId})::int`,
      start: sql<string>`min(${shows.showDate})::text`,
      end: sql<string>`max(${shows.showDate})::text`,
    })
    .from(tours)
    .leftJoin(shows, eq(shows.tourId, tours.tourId))
    .groupBy(tours.tourId)
    .having(sql`count(${shows.showId}) > 0`)
    .orderBy(sql`min(${shows.showDate}) desc nulls last`));
}

export async function getTourMeta(tourId: number): Promise<TourRow | null> {
  return cachedQuery("getTourMeta", [tourId], async () => {
    const [row] = await db
      .select({
        tourId: tours.tourId,
        name: tours.name,
        year: tours.year,
        shows: sql<number>`count(${shows.showId})::int`,
        start: sql<string>`min(${shows.showDate})::text`,
        end: sql<string>`max(${shows.showDate})::text`,
      })
      .from(tours)
      .leftJoin(shows, eq(shows.tourId, tours.tourId))
      .where(eq(tours.tourId, tourId))
      .groupBy(tours.tourId);
    return row ?? null;
  });
}

export type VenueRow = {
  venueId: number;
  name: string;
  city: string | null;
  state: string | null;
  country: string | null;
  capacity: number | null;
  shows: number;
  first: string | null;
  last: string | null;
};

export async function listVenues(opts?: { sort?: "shows" | "name"; q?: string }): Promise<VenueRow[]> {
  // Resolve to the two values the query reads. `sort` arrives from `searchParams`
  // and anything that isn't "name" means "shows", so keying on the raw options
  // let `?sort=anything` mint its own entry for the default listing.
  const sort = opts?.sort === "name" ? "name" : "shows";
  const term = searchTerm(opts?.q ?? "");
  return cachedQuery("listVenues", [sort, term], () => {
    const order =
      sort === "name"
        ? [asc(venues.name)]
        : [sql`count(${shows.showId}) desc`, asc(venues.name)];
    // Filter matches name, city, or state so "red rocks", "chicago", and "CO" all work.
    const like = term ? `%${escapeLike(term)}%` : null;
    const where = like
      ? sql`(${venues.name} ilike ${like} or ${venues.city} ilike ${like} or ${venues.state} ilike ${like})`
      : undefined;
    return db
      .select({
        venueId: venues.venueId,
        name: venues.name,
        city: venues.city,
        state: venues.state,
        country: venues.country,
        capacity: venues.capacity,
        shows: sql<number>`count(${shows.showId})::int`,
        first: sql<string>`min(${shows.showDate})::text`,
        last: sql<string>`max(${shows.showDate})::text`,
      })
      .from(venues)
      .leftJoin(shows, eq(shows.venueId, venues.venueId))
      .where(where)
      .groupBy(venues.venueId)
      .having(sql`count(${shows.showId}) > 0`)
      .orderBy(...order);
  });
}

export async function searchVenues(q: string, limit = 12): Promise<{ rows: VenueRow[]; total: number }> {
  const term = searchTerm(q);
  return cachedQuery("searchVenues", [term, limit], async () => {
    const like = `%${escapeLike(term)}%`;
    const where = sql`(${venues.name} ilike ${like} or ${venues.city} ilike ${like})`;
    const rows = await db
      .select({
        venueId: venues.venueId,
        name: venues.name,
        city: venues.city,
        state: venues.state,
        country: venues.country,
        capacity: venues.capacity,
        shows: sql<number>`count(${shows.showId})::int`,
        first: sql<string>`min(${shows.showDate})::text`,
        last: sql<string>`max(${shows.showDate})::text`,
      })
      .from(venues)
      .leftJoin(shows, eq(shows.venueId, venues.venueId))
      .where(where)
      .groupBy(venues.venueId)
      .having(sql`count(${shows.showId}) > 0`)
      .orderBy(sql`count(${shows.showId}) desc`)
      .limit(limit);

    // Full match count (same WHERE + the has-shows rule) so the UI can flag truncation.
    const [{ total }] = await db
      .select({ total: sql<number>`count(*)::int` })
      .from(venues)
      .where(sql`${where} and exists (select 1 from ${shows} where ${shows.venueId} = ${venues.venueId})`);

    return { rows, total };
  });
}

export async function searchTours(q: string, limit = 8): Promise<{ rows: TourRow[]; total: number }> {
  const term = searchTerm(q);
  return cachedQuery("searchTours", [term, limit], async () => {
    const like = `%${escapeLike(term)}%`;
    const where = sql`${tours.name} ilike ${like}`;
    const rows = await db
      .select({
        tourId: tours.tourId,
        name: tours.name,
        year: tours.year,
        shows: sql<number>`count(${shows.showId})::int`,
        start: sql<string>`min(${shows.showDate})::text`,
        end: sql<string>`max(${shows.showDate})::text`,
      })
      .from(tours)
      .leftJoin(shows, eq(shows.tourId, tours.tourId))
      .where(where)
      .groupBy(tours.tourId)
      .having(sql`count(${shows.showId}) > 0`)
      .orderBy(sql`min(${shows.showDate}) desc nulls last`)
      .limit(limit);

    // Full match count (same WHERE + the has-shows rule) so the UI can flag truncation.
    const [{ total }] = await db
      .select({ total: sql<number>`count(*)::int` })
      .from(tours)
      .where(sql`${where} and exists (select 1 from ${shows} where ${shows.tourId} = ${tours.tourId})`);

    return { rows, total };
  });
}

export async function getVenueMeta(venueId: number): Promise<VenueRow | null> {
  return cachedQuery("getVenueMeta", [venueId], async () => {
    const [row] = await db
      .select({
        venueId: venues.venueId,
        name: venues.name,
        city: venues.city,
        state: venues.state,
        country: venues.country,
        capacity: venues.capacity,
        shows: sql<number>`count(${shows.showId})::int`,
        first: sql<string>`min(${shows.showDate})::text`,
        last: sql<string>`max(${shows.showDate})::text`,
      })
      .from(venues)
      .leftJoin(shows, eq(shows.venueId, venues.venueId))
      .where(eq(venues.venueId, venueId))
      .groupBy(venues.venueId);
    return row ?? null;
  });
}

// ── Where Goose plays ─────────────────────────────────────────────────────────

// Raw-SQL row helpers, matching the pattern in songs.ts / discoveries.ts.
function allRows(result: unknown): Record<string, unknown>[] {
  const rows = Array.isArray(result) ? result : ((result as { rows?: unknown[] }).rows ?? []);
  return rows as Record<string, unknown>[];
}
const num = (v: unknown): number => Number(v ?? 0);
const strOrNull = (v: unknown): string | null => (v == null ? null : String(v));

export type StateShows = { state: string; shows: number; venues: number };
export type CountryShows = { country: string; shows: number; venues: number };

/**
 * elgoose's country field is free text, so the same place arrives under more
 * than one name: "UK" and "United Kingdom" are separate rows, and Canada shows
 * up once per province. Left alone the map would draw the UK twice and Canada
 * twice — so names are folded here, where the fix is one rule rather than a
 * special case in every consumer.
 */
export function normalizeCountry(raw: string | null): string {
  const c = (raw ?? "").trim();
  if (!c) return "USA";
  if (/^(usa|us|united states.*)$/i.test(c)) return "USA";
  if (/^(uk|united kingdom|england|scotland|wales)$/i.test(c)) return "United Kingdom";
  return c;
}

/** Shows and venues per US state, keyed by the USPS code the map draws with. */
export async function showsByState(): Promise<StateShows[]> {
  return cachedQuery("showsByState", [], async () => {
    const rows = allRows(await db.execute(sql`
      select v.state, count(distinct s.show_id)::int as shows, count(distinct v.venue_id)::int as venues
      from shows s
      join venues v on v.venue_id = s.venue_id
      where s.show_date <= ${today()}
        and v.state is not null
        and (v.country is null or v.country ~* '^(usa|us|united states)')
      group by v.state
    `));
    return rows
      .map((r) => ({ state: String(r.state).toUpperCase().trim(), shows: num(r.shows), venues: num(r.venues) }))
      .filter((r) => /^[A-Z]{2}$/.test(r.state));
  }, { varyByToday: true });
}

/** Shows and venues outside the US, folded onto one row per country. */
export async function showsByCountry(): Promise<CountryShows[]> {
  return cachedQuery("showsByCountry", [], async () => {
    const rows = allRows(await db.execute(sql`
      select v.country, count(distinct s.show_id)::int as shows, count(distinct v.venue_id)::int as venues
      from shows s
      join venues v on v.venue_id = s.venue_id
      where s.show_date <= ${today()}
        and v.country is not null
        and v.country !~* '^(usa|us|united states)'
      group by v.country
    `));
    const merged = new Map<string, CountryShows>();
    for (const r of rows) {
      const country = normalizeCountry(strOrNull(r.country));
      const at = merged.get(country) ?? { country, shows: 0, venues: 0 };
      at.shows += num(r.shows);
      at.venues += num(r.venues);
      merged.set(country, at);
    }
    return [...merged.values()].sort((a, b) => b.shows - a.shows || a.country.localeCompare(b.country));
  }, { varyByToday: true });
}

// ── The touring year ──────────────────────────────────────────────────────────

export type TourSpan = {
  tourId: number;
  name: string;
  start: string;
  end: string;
  shows: number;
  /** Every show date on the tour, so the bar can show its rhythm and not just its span. */
  dates: string[];
  /** Shows still ahead. A tour can be wholly upcoming (Fall 2026) or half-run
   * (Summer 2026), and a timeline that quietly dropped the future would be
   * telling you the band has stopped touring. */
  upcoming: number;
};

/**
 * elgoose files every show with no tour under a pseudo-tour literally named
 * "Not Part of a Tour". It is not a tour — it's the absence of one — and it
 * spans the entire career (2014→2026, 245 shows). Drawn on a timeline it would
 * be a twelve-year bar dwarfing every real run. Excluded here, and the shows it
 * holds are counted separately, because "a third of all shows belong to no tour"
 * is a fact, not a gap.
 */
export const NOT_A_TOUR = /^not part of a tour$/i;

export async function tourTimeline(): Promise<{ tours: TourSpan[]; untouredShows: number }> {
  return cachedQuery("tourTimeline", [], async () => {
    const rows = allRows(await db.execute(sql`
      select t.tour_id, t.name,
             min(s.show_date)::text as start,
             max(s.show_date)::text as "end",
             count(s.show_id)::int as shows,
             count(*) filter (where s.show_date > ${today()})::int as upcoming,
             array_agg(s.show_date::text order by s.show_date) as dates
      from tours t
      join shows s on s.tour_id = t.tour_id
      group by t.tour_id, t.name
      order by min(s.show_date) asc
    `));

    const tours: TourSpan[] = [];
    let untouredShows = 0;
    for (const r of rows) {
      const name = String(r.name);
      const shows = num(r.shows);
      if (NOT_A_TOUR.test(name)) {
        untouredShows += shows;
        continue;
      }
      tours.push({
        tourId: num(r.tour_id),
        name,
        start: String(r.start),
        end: String(r.end),
        shows,
        upcoming: num(r.upcoming),
        dates: (r.dates as string[] | null) ?? [],
      });
    }
    return { tours, untouredShows };
  }, { varyByToday: true });
}

// ── Tours as runs (3.0's tours page) ──────────────────────────────────────────

/** A tour as 3.0's tours page shelves it: the timeline's span, plus where each
 * show was, so a tile can print its route and the tour page its city count. */
export type TourRun = TourSpan & {
  /** "City, ST" (or "City, Country") for each show, in date order; null where
   * the venue has no city on file. */
  places: (string | null)[];
};

export async function tourRuns(): Promise<{ runs: TourRun[]; untouredShows: number }> {
  return cachedQuery("tourRuns", [], async () => {
    const rows = allRows(await db.execute(sql`
      select t.tour_id, t.name,
             min(s.show_date)::text as start,
             max(s.show_date)::text as "end",
             count(s.show_id)::int as shows,
             count(*) filter (where s.show_date > ${today()})::int as upcoming,
             array_agg(s.show_date::text order by s.show_date, s.show_order, s.show_id) as dates,
             array_agg(
               nullif(concat_ws(', ', v.city, coalesce(nullif(v.state, ''), nullif(v.country, 'USA'))), '')
               order by s.show_date, s.show_order, s.show_id
             ) as places
      from tours t
      join shows s on s.tour_id = t.tour_id
      left join venues v on v.venue_id = s.venue_id
      group by t.tour_id, t.name
      order by min(s.show_date) desc
    `));

    const runs: TourRun[] = [];
    let untouredShows = 0;
    for (const r of rows) {
      const name = String(r.name);
      const shows = num(r.shows);
      if (NOT_A_TOUR.test(name)) {
        untouredShows += shows;
        continue;
      }
      runs.push({
        tourId: num(r.tour_id),
        name,
        start: String(r.start),
        end: String(r.end),
        shows,
        upcoming: num(r.upcoming),
        dates: (r.dates as string[] | null) ?? [],
        places: ((r.places as (string | null)[] | null) ?? []).map((p) => (p ? String(p) : null)),
      });
    }
    return { runs, untouredShows };
  }, { varyByToday: true });
}

// ── The career ────────────────────────────────────────────────────────────────

export type CareerYear = {
  year: number;
  /** Shows elgoose has logged for the year. */
  shows: number;
  /** …of which this many have a setlist. The rest are known to have happened
   * and nothing more. */
  documented: number;
  performances: number;
  uniqueSongs: number;
  debuts: number;
  /** The current year is still running: its bar is a partial count, not a low one. */
  partial: boolean;
};

/**
 * A year, as more than a row.
 *
 * The catalog's early years are badly documented — 2017 has 107 shows logged
 * and setlists for 37 of them — and the page has been printing "107 shows · 343
 * songs played" side by side, which invites you to read 343 songs across 107
 * shows. They describe different sets of shows. So coverage is returned, not
 * buried: an undocumented show is drawn, hatched, because "we know this happened
 * and nothing else" is a fact about the archive worth seeing.
 */
export async function careerYears(): Promise<CareerYear[]> {
  return cachedQuery("careerYears", [], async () => {
    const rows = allRows(await db.execute(sql`
      with per_show as (
        select s.show_id, s.venue_id,
               extract(year from s.show_date)::int as year,
               (select count(*) from performances p where p.show_id = s.show_id)::int as songs
        from shows s
        where s.show_date <= ${today()}
      ),
      debut as (
        select p.song_id, extract(year from min(s.show_date))::int as year
        from performances p
        join shows s on s.show_id = p.show_id
        where s.show_date <= ${today()}
        group by p.song_id
      )
      select ps.year,
             count(*)::int as shows,
             count(*) filter (where ps.songs > 0)::int as documented,
             coalesce(sum(ps.songs), 0)::int as performances,
             (select count(distinct p.song_id)
                from performances p join shows s2 on s2.show_id = p.show_id
               where extract(year from s2.show_date)::int = ps.year)::int as unique_songs,
             (select count(*) from debut d where d.year = ps.year)::int as debuts
      from per_show ps
      group by ps.year
      order by ps.year asc
    `));
    const thisYear = etYear();
    return rows.map((r) => ({
      year: num(r.year),
      shows: num(r.shows),
      documented: num(r.documented),
      performances: num(r.performances),
      uniqueSongs: num(r.unique_songs),
      debuts: num(r.debuts),
      partial: num(r.year) === thisYear,
  }));
  }, { varyByToday: true });
}
