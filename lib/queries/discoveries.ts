import { db } from "@/db/client";
import { sql } from "drizzle-orm";
import { WEEKDAYS } from "@/lib/queries/format";
import { today } from "./today";
import { cachedQuery } from "./cache";
import { showOrdinalSql } from "./show-ordinal";

function allRows(result: unknown): Record<string, unknown>[] {
  const rows = Array.isArray(result) ? result : ((result as { rows?: unknown[] }).rows ?? []);
  return rows as Record<string, unknown>[];
}
const num = (v: unknown): number => Number(v ?? 0);
const numOrNull = (v: unknown): number | null => (v == null ? null : Number(v));
const strOrNull = (v: unknown): string | null => (v == null ? null : String(v));

/** Minimum total plays for a song to qualify as "on the shelf" — filters
 * one-offs and covers that were never really in the rotation. */
export const SHELF_MIN_PLAYS = 6;
/** Non-songs that no naming convention catches, so they're named outright.
 * Compared case-insensitively against `songs.name`. */
export const SHELF_EXCLUDED_NAMES = ["trevor reads poetry", "drums"];
/** Minimum shows at a venue for its jam ratio to be reported. */
export const DEEPEST_MIN_SHOWS = 3;
/** How many transitions the Flow State list surfaces. */
export const TRANSITIONS_TOP_N = 15;

export type DayOfWeekJamsRow = {
  dow: number;
  dayName: string;
  totalShows: number;
  avgJams: number;
};

/**
 * How far the jam charts have actually been read: the newest show carrying an
 * entry, or today if none ever has.
 *
 * Every jam reading stops here rather than at today. The charts are filed by
 * hand weeks behind the setlists, so the shows past this date aren't quiet
 * ones — they're unread, and averaging them in scores a night against a chart
 * nobody has written. Bounding the window is the difference between "no jams"
 * and "no data", which is the whole point of the reading. See
 * lib/queries/jam-charts.ts, which reads the same frontier for the show page.
 *
 * Built per call, not once at import: it binds today's date, and a warm
 * serverless instance outlives midnight. Same reason `showSeq` in
 * lib/queries/songs.ts is a function.
 */
const chartedThrough = () => sql`
  charted as (
    select coalesce(max(s.show_date), ${today()}) as through
    from shows s
    join performances p on p.show_id = s.show_id
    where p.is_jamchart = true
      and s.show_date <= ${today()}
  )`;

/** Average number of jam-tagged performances per show, by day of the week.
 * Shows with zero jams still count (LEFT JOIN → 0 contribution to the avg).
 *
 * But only shows we have a setlist for. A fifth of the show rows are dates
 * elgoose knows about with no music logged against them — announced-and-never-
 * filed, festival drop-ins, the long unlogged tail before 2019. Counted, each
 * one is a silent zero: it drags the average down and, worse, inflates the
 * `total_shows` the dial spends as evidence weight, so a spoke claims a
 * thickness its setlists don't back. Absence of a setlist is not a quiet night. */
export async function dayOfWeekJams(): Promise<DayOfWeekJamsRow[]> {
  return cachedQuery("dayOfWeekJams", [], async () => {
    const rows = allRows(await db.execute(sql`
      with ${chartedThrough()},
      show_jams as (
        select s.show_id,
               extract(dow from s.show_date)::int as dow,
               count(p.unique_id)::int as jam_count
        from shows s
        left join performances p
          on p.show_id = s.show_id
         and p.is_jamchart = true
        where s.show_date <= (select through from charted)
          and exists (select 1 from performances played where played.show_id = s.show_id)
        group by s.show_id, s.show_date
      )
      select dow,
             count(show_id)::int as total_shows,
             avg(jam_count)::float as avg_jams
      from show_jams
      group by dow
      order by dow
    `));
    return rows.map((r) => {
      const d = num(r.dow);
      return { dow: d, dayName: WEEKDAYS[d] ?? "", totalShows: num(r.total_shows), avgJams: num(r.avg_jams) };
  });
  }, { varyByToday: true });
}

export type TransitionRow = {
  sourceName: string;
  sourceSlug: string | null;
  targetName: string;
  targetSlug: string | null;
  count: number;
};

/** Top segued transitions (transition column contains ">"), across all sets. */
export async function topTransitions(): Promise<TransitionRow[]> {
  return cachedQuery("topTransitions", [], async () => {
    const rows = allRows(await db.execute(sql`
      with adj as (
        select p.show_id,
               p.song_id as source_id,
               lead(p.song_id) over (
                 partition by p.show_id, p.set_type, p.set_number
                 order by p.position
               ) as target_id,
               p.transition
        from performances p
      )
      select s1.name  as source_name, s1.slug as source_slug,
             s2.name  as target_name, s2.slug as target_slug,
             count(*)::int as ct
      from adj a
      join songs s1 on s1.song_id = a.source_id
      join songs s2 on s2.song_id = a.target_id
      where a.target_id is not null
        and a.transition is not null
        and a.transition like '%>%'
      group by s1.name, s1.slug, s2.name, s2.slug
      having count(*) > 1
      order by ct desc, lower(s1.name), lower(s2.name)
      limit ${TRANSITIONS_TOP_N}
    `));
    return rows.map((r) => ({
      sourceName: String(r.source_name),
      sourceSlug: strOrNull(r.source_slug),
      targetName: String(r.target_name),
      targetSlug: strOrNull(r.target_slug),
      count: num(r.ct),
  }));
  });
}

export type CoachsNoteRow = {
  showId: number;
  showDate: string;
  showOrder: number | null;
  venueName: string | null;
  coachNotes: string;
  bandcampUrl: string | null;
};

/** Most recent shows with populated coach's notes (from bandcamp releases). */
export async function coachsNotes(): Promise<CoachsNoteRow[]> {
  return cachedQuery("coachsNotes", [], async () => {
    const rows = allRows(await db.execute(sql`
      select s.show_id,
             s.show_date::text as show_date,
             ${showOrdinalSql("s")} as show_order,
             v.name as venue_name,
             s.coach_notes,
             s.bandcamp_url
      from shows s
      left join venues v on v.venue_id = s.venue_id
      where s.coach_notes is not null
        and s.coach_notes <> ''
      order by s.show_date desc, coalesce(s.show_order, 1) desc, s.show_id desc
      limit 5
    `));
    return rows.map((r) => ({
      showId: num(r.show_id),
      showDate: String(r.show_date),
      showOrder: numOrNull(r.show_order),
      venueName: strOrNull(r.venue_name),
      coachNotes: String(r.coach_notes),
      bandcampUrl: strOrNull(r.bandcamp_url),
  }));
  });
}

/**
 * An original that is a song: `is_original`, minus the jams, bracketed
 * ambient segments, interstitials and SHELF_EXCLUDED_NAMES that elgoose also
 * tags as originals (see originalsOnTheShelf for the conventions). Reads the
 * songs table as `so`. Shared so every reading of "originals" drops the same
 * rows.
 */
export const SONGLIKE_ORIGINAL = sql`(so.is_original = true
        and so.name !~* '(^|\\s)jam$'
        and so.name !~ '^[(]'
        and so.name !~* '^interlude(\\s|$)'
        and lower(so.name) not in (${sql.join(SHELF_EXCLUDED_NAMES.map((n) => sql`${n}`), sql`, `)}))`;

export type ShelfRow = {
  songId: number;
  name: string;
  slug: string | null;
  lastPlayedDate: string;
  totalPlays: number;
  daysSincePlayed: number;
};

/** Original songs the band hasn't played in the longest time. Filters songs
 * with fewer than SHELF_MIN_PLAYS lifetime plays so one-offs don't dominate.
 *
 * elgoose tags improvised jams, ambient segments and interstitials as
 * `is_original` songs. Left in, they crowd out the actual shelved originals —
 * an untouched-for-years "Jam" is not a song the band has shelved. Three
 * naming conventions catch nearly all of them, and matching the convention
 * rather than a fixed list means the nightly sync can add new ones without
 * this list going stale:
 *
 *   "Jam", "20 Minute Jam", "Beast Pose Jam"  → a name that ends in "Jam"
 *   "(dawn)", "(((postplace)))"               → bracketed ambient segments
 *   "Interlude I", "Interlude II"             → interstitials
 *
 * Anything conventionless is named in SHELF_EXCLUDED_NAMES. The filters are
 * safe for covers that open with a bracket — "(Marie's The Name) His Latest
 * Flame" — since `is_original` already excludes those. */
export async function originalsOnTheShelf(): Promise<ShelfRow[]> {
  return cachedQuery("originalsOnTheShelf", [], async () => {
    const rows = allRows(await db.execute(sql`
      select so.song_id,
             so.name,
             so.slug,
             max(sh.show_date)::text as last_played_date,
             count(*)::int as total_plays,
             (${today()} - max(sh.show_date))::int as days_since_played
      from performances p
      join shows sh on sh.show_id = p.show_id
      join songs so on so.song_id = p.song_id
      where ${SONGLIKE_ORIGINAL}
        and sh.show_date <= ${today()}
      group by so.song_id, so.name, so.slug
      having count(*) >= ${SHELF_MIN_PLAYS}
      order by max(sh.show_date) asc, lower(so.name) asc
      limit 10
    `));
    return rows.map((r) => ({
      songId: num(r.song_id),
      name: String(r.name),
      slug: strOrNull(r.slug),
      lastPlayedDate: String(r.last_played_date),
      totalPlays: num(r.total_plays),
      daysSincePlayed: num(r.days_since_played),
  }));
  }, { varyByToday: true });
}

export type DeepestVenueRow = {
  venueId: number;
  name: string;
  slug: string | null;
  totalShows: number;
  totalPerformances: number;
  totalJams: number;
  jamPercentage: number;
};

/** Venues where the band digs deepest — highest jam ratio, min DEEPEST_MIN_SHOWS
 * shows so a single hot night can't top the list.
 *
 * Both the ratio and that minimum count charted shows only. A room whose most
 * recent night is still unread therefore drops a show, and can fall under the
 * threshold until the charts catch up — right, on both counts: an unread show
 * would otherwise dilute the ratio with jams nobody has looked for, and the
 * minimum exists to demand a real sample, which an unread night is not. */
export async function deepestVenues(): Promise<DeepestVenueRow[]> {
  return cachedQuery("deepestVenues", [], async () => {
    const rows = allRows(await db.execute(sql`
      with ${chartedThrough()},
      venue_perf as (
        select v.venue_id,
               v.name,
               v.slug,
               count(distinct sh.show_id)::int as total_shows,
               count(p.unique_id)::int as total_performances,
               sum(case when p.is_jamchart = true then 1 else 0 end)::int as total_jams
        from venues v
        join shows sh on sh.venue_id = v.venue_id
        join performances p on p.show_id = sh.show_id
        where sh.show_date <= (select through from charted)
        group by v.venue_id, v.name, v.slug
      )
      select venue_id, name, slug, total_shows, total_performances, total_jams,
             round((total_jams::numeric / nullif(total_performances, 0)) * 100, 1)::float as jam_pct
      from venue_perf
      where total_shows >= ${DEEPEST_MIN_SHOWS}
        and total_performances > 0
      order by jam_pct desc nulls last, total_jams desc
      limit 10
    `));
    return rows.map((r) => ({
      venueId: num(r.venue_id),
      name: String(r.name),
      slug: strOrNull(r.slug),
      totalShows: num(r.total_shows),
      totalPerformances: num(r.total_performances),
      totalJams: num(r.total_jams),
      jamPercentage: num(r.jam_pct),
  }));
  }, { varyByToday: true });
}
