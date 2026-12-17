import { db } from "@/db/client";
import { shows, venues, tours, performances, songs } from "@/db/schema";
import { and, asc, desc, eq, sql } from "drizzle-orm";
import { p95, isDustedOffGap, firstPlayFlags } from "./songs";
import { normalizeDateQuery } from "./search-dates";
import { escapeLike, positiveInt, searchTerm } from "@/lib/util";
import { today } from "./today";
import { CATALOG_TAG, cachedQuery, showDateTag, showIdTag } from "./cache";
import { showOrdinalSql } from "./show-ordinal";

function allRows(result: unknown): Record<string, unknown>[] {
  const rows = Array.isArray(result) ? result : ((result as { rows?: unknown[] }).rows ?? []);
  return rows as Record<string, unknown>[];
}

export type ShowSummary = {
  showId: number;
  date: string;
  /** The show's number within its date (showOrdinalSql) — what `?n=` addresses.
   *  elgoose's show_order, except on dates where that can't tell the shows apart. */
  order: number | null;
  venue: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  tour: string | null;
  tourId: number | null;
  songCount: number;
  hasNotes: boolean;
  /** The cover of the band's Bandcamp release of this night (an art id; build
   *  the URL with bandcampArtUrl). Null until a release is out and imported —
   *  always null for tonight's show. Optional so hand-built summaries (tests,
   *  raw-SQL readers) needn't carry it. */
  artId?: string | null;
};

// Correlated subqueries keep these single-row-per-show (no GROUP BY gymnastics).
const songCountSql = sql<number>`(select count(*)::int from performances p where p.show_id = ${shows.showId})`;
const hasNotesSql = sql<boolean>`(${shows.notes} is not null and ${shows.notes} <> '')`;
// elgoose files tourless shows under a pseudo-tour named "Not Part of a Tour".
// That is the absence of a tour, not a tour — a show summary carries null so
// no page renders the upstream placeholder as if it were a run.
const tourNameSql = sql<string | null>`nullif(${tours.name}, 'Not Part of a Tour')`;

const orderSql = () => sql<number>`${showOrdinalSql()}`;

function summaryColumns() {
  return {
    showId: shows.showId,
    date: shows.showDate,
    order: orderSql(),
    venue: venues.name,
    city: venues.city,
    state: venues.state,
    country: venues.country,
    tour: tourNameSql,
    tourId: shows.tourId,
    songCount: songCountSql,
    hasNotes: hasNotesSql,
    artId: shows.bandcampArtId,
  };
}

function baseShowQuery() {
  return db
    .select(summaryColumns())
    .from(shows)
    .leftJoin(venues, eq(venues.venueId, shows.venueId))
    .leftJoin(tours, eq(tours.tourId, shows.tourId));
}

export async function getRecentShows(limit = 6): Promise<ShowSummary[]> {
  return cachedQuery("getRecentShows", [limit], () =>
    baseShowQuery()
      .where(sql`${shows.showDate} <= ${today()}`)
      .orderBy(desc(shows.showDate), desc(orderSql()))
      .limit(limit),
  { varyByToday: true });
}

export async function getUpcomingShows(limit = 5): Promise<ShowSummary[]> {
  return cachedQuery("getUpcomingShows", [limit], () =>
    baseShowQuery()
      .where(sql`${shows.showDate} > ${today()}`)
      .orderBy(asc(shows.showDate), asc(orderSql()))
      .limit(limit),
  { varyByToday: true });
}

/**
 * The latest shows before today, newest first, with their venue id — what the
 * home page reads "where it left off" from (`pickRun` in lib/home.ts groups
 * the nights at one venue). Today's shows are tonight's, so they stay out.
 * A past show with no setlist logged is still here: it is where the band left
 * off, even before its setlist lands.
 */
export async function getLastRunShows(limit = 8): Promise<(ShowSummary & { venueId: number | null })[]> {
  return cachedQuery("getLastRunShows", [limit], () =>
    db
      .select({ ...summaryColumns(), venueId: shows.venueId })
      .from(shows)
      .leftJoin(venues, eq(venues.venueId, shows.venueId))
      .leftJoin(tours, eq(tours.tourId, shows.tourId))
      .where(sql`${shows.showDate} < ${today()}`)
      .orderBy(desc(shows.showDate), desc(orderSql()))
      .limit(limit),
  { varyByToday: true });
}

/** Past shows that happened on today's month + day, most recent first. */
export async function getOnThisDay(): Promise<ShowSummary[]> {
  return cachedQuery("getOnThisDay", [], () =>
    baseShowQuery()
      .where(sql`to_char(${shows.showDate}, 'MM-DD') = to_char(${today()}, 'MM-DD') and ${shows.showDate} < ${today()}`)
      .orderBy(desc(shows.showDate)),
  { varyByToday: true });
}

export async function getShowsOnDate(date: string): Promise<ShowSummary[]> {
  return cachedQuery("getShowsOnDate", [date], () =>
    baseShowQuery()
      .where(eq(shows.showDate, date))
      .orderBy(asc(orderSql())),
  { tags: [CATALOG_TAG, showDateTag(date)] });
}

/**
 * Shows dated today — the home page's Tonight banner. Usually one show, but
 * multi-show days (matinee + evening) return all of them in show order.
 * getRecentShows still includes today (date <= today); callers that
 * hoist tonight into its own treatment filter these ids out themselves.
 */
export async function getTonightShows(): Promise<ShowSummary[]> {
  return cachedQuery("getTonightShows", [], () =>
    baseShowQuery()
      .where(sql`${shows.showDate} = ${today()}`)
      .orderBy(asc(orderSql())),
  { varyByToday: true });
}

export type ShowDetail = ShowSummary & {
  /** elgoose's show_order as filed — for copy that speaks of order, which the
   *  derived `order` must not (see showOrdinalSql). */
  sourceOrder: number | null;
  venueId: number | null;
  permalink: string | null;
  notes: string | null;
  /** The band's own release of this night, when they've put one out. */
  bandcampUrl: string | null;
  /** The nugs container resolved for this night, or null when we couldn't
   *  resolve one. Null means "link to a search", never "not on nugs". */
  nugsContainerId: number | null;
  nugsHasVideo: boolean | null;
};

export async function getShowDetails(date: string): Promise<ShowDetail[]> {
  return cachedQuery("getShowDetails", [date], () =>
    db
      .select({
        ...summaryColumns(),
        sourceOrder: shows.showOrder,
        venueId: shows.venueId,
        permalink: shows.permalink,
        notes: shows.notes,
        bandcampUrl: shows.bandcampUrl,
        nugsContainerId: shows.nugsContainerId,
        nugsHasVideo: shows.nugsHasVideo,
      })
      .from(shows)
      .leftJoin(venues, eq(venues.venueId, shows.venueId))
      .leftJoin(tours, eq(tours.tourId, shows.tourId))
      .where(eq(shows.showDate, date))
      .orderBy(asc(orderSql())),
  { tags: [CATALOG_TAG, showDateTag(date)] });
}

export type SetlistEntry = {
  uniqueId: string;
  songId: number;
  song: string;
  slug: string | null;
  setType: string | null;
  setNumber: string | null;
  position: number | null;
  trackTime: string | null;
  transition: string | null;
  isJamchart: boolean;
  jamchartNotes: string | null;
  isReprise: boolean;
  isOriginal: boolean;
  originalArtist: string | null;
  footnote: string | null;
  gap: number | null;
  isDustedOff: boolean;
};

export async function getSetlist(showId: number): Promise<SetlistEntry[]> {
  return cachedQuery("getSetlist", [showId], async () => {
    const typeRank = sql<number>`case ${performances.setType}
      when 'Soundcheck' then 0 when 'Set' then 1 when 'Encore' then 2 else 3 end`;
    const rows = await db
      .select({
        uniqueId: performances.uniqueId,
        songId: performances.songId,
        song: songs.name,
        slug: songs.slug,
        setType: performances.setType,
        setNumber: performances.setNumber,
        position: performances.position,
        trackTime: performances.trackTime,
        transition: performances.transition,
        isJamchart: performances.isJamchart,
        jamchartNotes: performances.jamchartNotes,
        isReprise: performances.isReprise,
        isOriginal: songs.isOriginal,
        originalArtist: songs.originalArtist,
        footnote: performances.footnote,
      })
      .from(performances)
      .innerJoin(songs, eq(songs.songId, performances.songId))
      .where(eq(performances.showId, showId))
      .orderBy(typeRank, asc(performances.setNumber), asc(performances.position));

    // compute per-song gap at THIS show + the full gap series (for TS-side p95, matching song page logic)
    const gapRows = allRows(await db.execute(sql`
      with show_seq as (
        select s.show_id, row_number() over (order by s.show_date, coalesce(s.show_order,1), s.show_id) as seq
        from shows s where s.show_date <= ${today()} and exists (select 1 from performances p where p.show_id = s.show_id)
      ),
      song_show as (select distinct p.song_id, ss.seq, ss.show_id from performances p join show_seq ss on ss.show_id = p.show_id),
      gapped as (select song_id, seq, show_id, seq - lag(seq) over (partition by song_id order by seq) - 1 as gap from song_show),
      this_show as (select song_id, gap from gapped where show_id = ${showId})
      select ts.song_id, ts.gap as this_gap,
             array_agg(g.gap) filter (where g.gap is not null) as gaps
      from this_show ts join gapped g on g.song_id = ts.song_id
      group by ts.song_id, ts.gap
    `));
    const bySong = new Map<number, { thisGap: number | null; gaps: number[] }>();
    for (const r of gapRows) {
      const raw = r.gaps;
      const gaps: number[] = Array.isArray(raw) ? raw.map(Number) : [];
      bySong.set(Number(r.song_id), { thisGap: r.this_gap == null ? null : Number(r.this_gap), gaps });
    }
    // Rows are in play order, so the first appearance of a song is the return;
    // a reprise later the same night is the same homecoming, not another one.
    const firstPlay = firstPlayFlags(rows.map((e) => e.songId));
    return rows.map((e, i) => {
      const info = bySong.get(e.songId);
      const gap = info?.thisGap ?? null;
      const isDustedOff = firstPlay[i] && isDustedOffGap(gap, info?.gaps ?? []);
      return { ...e, gap, isDustedOff };
    });
  }, { tags: [CATALOG_TAG, showIdTag(showId)], varyByToday: true });
}

/**
 * 1-based position of a show in the chronological ledger of played shows —
 * the almanac's "Entry No. N". Walks the same sequence showSeq() numbers
 * (`(show_date, show_order, show_id)`, played shows with performances
 * only), so the stamp always agrees with the gap math.
 *
 * One COUNT over `shows` (small, shows_date_idx) with an EXISTS probe of
 * perf_show_idx per row — no scan of `performances`. `counted` says whether
 * the requested show itself made the cut; if it didn't (upcoming, or played
 * but nothing logged yet), the count is meaningless for it and the answer is
 * null — the page drops the stamp/folio rather than print a wrong number.
 */
export async function getShowEntryNumber(date: string, order: number | null): Promise<number | null> {
  return cachedQuery("getShowEntryNumber", [date, order], async () => {
    const ord = order ?? 1;
    const [row] = allRows(await db.execute(sql`
      select count(*)::int as n,
             bool_or(s.show_date = ${date}::date and ${showOrdinalSql("s")} = ${ord}) as counted
      from shows s
      where (s.show_date, ${showOrdinalSql("s")}) <= (${date}::date, ${ord})
        and s.show_date <= ${today()}
        and exists (select 1 from performances p where p.show_id = s.show_id)
    `));
    return row?.counted ? Number(row.n) : null;
  }, { tags: [CATALOG_TAG, showDateTag(date)], varyByToday: true });
}

export type ShowNeighbor = { date: string; order: number | null; venue: string | null; city: string | null; state: string | null } | null;

export async function getShowNeighbors(
  date: string,
  order: number | null,
): Promise<{ prev: ShowNeighbor; next: ShowNeighbor }> {
  return cachedQuery("getShowNeighbors", [date, order], async () => {
    const ord = order ?? 1;
    const cols = {
      date: shows.showDate,
      order: orderSql(),
      venue: venues.name,
      city: venues.city,
      state: venues.state,
    };
    // Walk the true chronological sequence (date, show_order) so multi-show
    // dates step through show 1 → 2 → n before crossing to the next date.
    const seqOrder = showOrdinalSql();
    const [prev] = await db
      .select(cols)
      .from(shows)
      .leftJoin(venues, eq(venues.venueId, shows.venueId))
      .where(sql`(${shows.showDate}, ${seqOrder}) < (${date}::date, ${ord})`)
      .orderBy(desc(shows.showDate), desc(seqOrder))
      .limit(1);
    const [next] = await db
      .select(cols)
      .from(shows)
      .leftJoin(venues, eq(venues.venueId, shows.venueId))
      .where(sql`(${shows.showDate}, ${seqOrder}) > (${date}::date, ${ord})`)
      .orderBy(asc(shows.showDate), asc(seqOrder))
      .limit(1);
    return { prev: prev ?? null, next: next ?? null };
    // Catalog-tagged only, deliberately. Every row here describes an *adjacent*
    // show, so `show:<date>` would name a tag that cannot fire when this answer
    // changes: a pull on the 27th busts `show:2026-08-27`, never the `show:2026-08-26`
    // entry that holds the 27th's venue. The neighbor dates aren't known until
    // the query has run, so there is no tag to name here — better to claim no
    // targeted freshness than to imply freshness the tag doesn't deliver. The
    // hourly TTL and the nightly catalog bust are what keep this current.
  });
}

export type ShowListFilter = {
  year?: number;
  tourId?: number;
  venueId?: number;
  page?: number;
  perPage?: number;
  dir?: "asc" | "desc";
};

export async function listShows(filter: ShowListFilter): Promise<{ rows: ShowSummary[]; total: number }> {
  // Resolve the filter before the key is built, and key on the resolved values.
  // The query already collapsed `undefined`, `0` and a negative page onto page 1
  // and `dir` onto "desc"; keying on the raw filter filed each spelling as its
  // own hour-long entry for one answer, and `/shows?page=` is public.
  const year = filter.year || null;
  const tourId = filter.tourId || null;
  const venueId = filter.venueId || null;
  const dir = filter.dir === "asc" ? "asc" : "desc";
  const perPage = positiveInt(filter.perPage, 30);
  const page = positiveInt(filter.page, 1);
  return cachedQuery("listShows", [year, tourId, venueId, dir, page, perPage], async () => {
    const conds = [];
    if (year) conds.push(sql`extract(year from ${shows.showDate}) = ${year}`);
    if (tourId) conds.push(eq(shows.tourId, tourId));
    if (venueId) conds.push(eq(shows.venueId, venueId));
    const where = conds.length ? and(...conds) : undefined;

    const rows = await baseShowQuery()
      .where(where)
      .orderBy(
        dir === "asc" ? asc(shows.showDate) : desc(shows.showDate),
        dir === "asc" ? asc(orderSql()) : desc(orderSql()),
      )
      .limit(perPage)
      .offset((page - 1) * perPage);

    const [{ total }] = await db
      .select({ total: sql<number>`count(*)::int` })
      .from(shows)
      .where(where);

    return { rows, total };
  });
}

/**
 * Locate the most recent show that has already happened (date <= today) within
 * the active filter, and work out which page it lands on given the current sort
 * direction and page size — so the UI can deep-link straight to it.
 */
export async function findLatestPastShow(
  filter: ShowListFilter,
): Promise<{ showId: number; date: string; isToday: boolean; page: number } | null> {
  // Same resolve-then-key rule as listShows: the key reads the values the query
  // runs on, not the spelling the caller happened to use.
  const year = filter.year || null;
  const tourId = filter.tourId || null;
  const venueId = filter.venueId || null;
  const dir = filter.dir === "asc" ? "asc" : "desc";
  const perPage = positiveInt(filter.perPage, 30);
  return cachedQuery("findLatestPastShow", [year, tourId, venueId, dir, perPage], async () => {
    const conds = [];
    if (year) conds.push(sql`extract(year from ${shows.showDate}) = ${year}`);
    if (tourId) conds.push(eq(shows.tourId, tourId));
    if (venueId) conds.push(eq(shows.venueId, venueId));
    const filterWhere = conds.length ? and(...conds) : undefined;
    const withFilter = (extra: ReturnType<typeof sql>) =>
      filterWhere ? and(filterWhere, extra) : extra;

    const [target] = await db
      .select({
        showId: shows.showId,
        date: shows.showDate,
        order: orderSql(),
        isToday: sql<boolean>`${shows.showDate} = ${today()}`,
      })
      .from(shows)
      .where(withFilter(sql`${shows.showDate} <= ${today()}`))
      .orderBy(desc(shows.showDate), desc(orderSql()))
      .limit(1);
    if (!target) return null;

    const ord = target.order ?? 1;
    const cmp =
      dir === "asc"
        ? sql`(${shows.showDate}, ${showOrdinalSql()}) <= (${target.date}::date, ${ord})`
        : sql`(${shows.showDate}, ${showOrdinalSql()}) >= (${target.date}::date, ${ord})`;
    const [{ rank }] = await db
      .select({ rank: sql<number>`count(*)::int` })
      .from(shows)
      .where(withFilter(cmp));

    return {
      showId: target.showId,
      date: target.date,
      isToday: Boolean(target.isToday),
      page: Math.max(1, Math.ceil(rank / perPage)),
    };
  }, { varyByToday: true });
}

/**
 * Global search over shows. Date-shaped queries ("2024-08-07", "8/7/2024",
 * "aug 7 2024") match show_date exactly; a month + day with no year
 * ("july 10", "7/10") matches that date across every year. Everything else
 * substring-matches the date text, venue name, and city. `total` is the full
 * match count so the UI can say when `rows` is truncated.
 */
export async function searchShows(q: string, limit = 24): Promise<{ rows: ShowSummary[]; total: number }> {
  // One canonical term for the key and the query. `normalizeDateQuery` already
  // trims and lower-cases internally, and the fallback is `ilike`, so this
  // changes no result — it just stops "Goose", "goose" and " goose " from
  // filing three cache entries for one answer.
  const term = searchTerm(q);
  return cachedQuery("searchShows", [term, limit], async () => {
    const like = `%${escapeLike(term)}%`;
    const date = normalizeDateQuery(term);
    const where = date?.iso
      ? eq(shows.showDate, date.iso)
      : date?.monthDay
        ? sql`to_char(${shows.showDate}, 'MM-DD') = ${date.monthDay}`
        : sql`(${shows.showDate}::text ilike ${like} or ${venues.name} ilike ${like} or ${venues.city} ilike ${like})`;

    const rows = await baseShowQuery()
      .where(where)
      .orderBy(desc(shows.showDate), desc(orderSql()))
      .limit(limit);

    const [{ total }] = await db
      .select({ total: sql<number>`count(*)::int` })
      .from(shows)
      .leftJoin(venues, eq(venues.venueId, shows.venueId))
      .where(where);

    return { rows, total };
  });
}

/** How many shows currently resolve to a nugs container. The /listen-links page
 *  states this at render time — copy rule 5: never hard-code a figure the
 *  nightly import can change. Resolved means "we matched a container", NOT
 *  "the rest aren't on nugs" — the site cannot know that. */
export async function getNugsCoverage(): Promise<{ resolved: number; total: number }> {
  return cachedQuery("getNugsCoverage", [], async () => {
    const [row] = await db
      .select({
        resolved: sql<number>`count(*) filter (where ${shows.nugsContainerId} is not null)::int`,
        total: sql<number>`count(*)::int`,
      })
      .from(shows);
    return row ?? { resolved: 0, total: 0 };
  });
}
