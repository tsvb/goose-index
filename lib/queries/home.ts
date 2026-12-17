import { db } from "@/db/client";
import { sql } from "drizzle-orm";
import { today } from "./today";
import { cachedQuery } from "./cache";
import { isDustedOffGap, showSeq } from "./songs";
import { SONGLIKE_ORIGINAL } from "./discoveries";

/*
 * The home page's readings: where the band left off, which songs have been
 * gone longer than ever, and the tour the next show leads into. Gaps are
 * counted on `showSeq()` — the sequence every cut and setlist badge counts on —
 * so a number here can't disagree with the page it links to.
 */

function allRows(result: unknown): Record<string, unknown>[] {
  const rows = Array.isArray(result) ? result : ((result as { rows?: unknown[] }).rows ?? []);
  return rows as Record<string, unknown>[];
}
const num = (v: unknown): number => Number(v ?? 0);
const strOrNull = (v: unknown): string | null => (v == null ? null : String(v));

export type RunSong = { showId: number; name: string; slug: string | null; gap: number | null };
export type RunSongs = {
  /** Songs whose first play ever was one of these shows, in play order. */
  debuts: RunSong[];
  /** Songs back after a long gap — the setlist's "Dusted Off" rows, by the same
   *  test (`isDustedOffGap`) — longest gap first. */
  returns: (RunSong & { gap: number })[];
};

/** The debuts and the long-gap returns across a run of shows. */
export async function getRunSongs(showIds: number[]): Promise<RunSongs> {
  if (showIds.length === 0) return { debuts: [], returns: [] };
  const ids = [...showIds].sort((a, b) => a - b);
  return cachedQuery("getRunSongs", [ids], async () => {
    const rows = allRows(await db.execute(sql`
      with ${showSeq()},
      run as (
        select song_id, show_id, seq, gap from gapped
        where show_id in (${sql.join(ids.map((id) => sql`${id}`), sql`, `)})
      ),
      history as (
        select g.song_id, array_agg(g.gap) filter (where g.gap is not null) as gaps
        from gapped g where g.song_id in (select song_id from run)
        group by g.song_id
      )
      select r.show_id, r.gap, h.gaps, so.name, so.slug,
             (select min(p.position) from performances p
              where p.show_id = r.show_id and p.song_id = r.song_id) as first_position
      from run r
      join history h on h.song_id = r.song_id
      join songs so on so.song_id = r.song_id
      order by r.seq, first_position nulls last, so.name
    `));
    const debuts: RunSong[] = [];
    const returns: (RunSong & { gap: number })[] = [];
    for (const r of rows) {
      const song = { showId: num(r.show_id), name: String(r.name), slug: strOrNull(r.slug) };
      if (r.gap == null) {
        debuts.push({ ...song, gap: null });
        continue;
      }
      const gap = num(r.gap);
      const gaps = Array.isArray(r.gaps) ? r.gaps.map(Number) : [];
      if (isDustedOffGap(gap, gaps)) returns.push({ ...song, gap });
    }
    returns.sort((a, b) => b.gap - a.gap);
    return { debuts, returns };
  }, { varyByToday: true });
}

/**
 * Plays an original needs before "gone longer than ever" is worth saying. A
 * song played a handful of times has only a few gaps, so its longest is a
 * low bar and the list fills with one-off oddities. At 20 plays the gaps it
 * clears were set by a song that was in rotation.
 */
export const GONE_MIN_PLAYS = 20;

export type GoneRow = {
  name: string;
  slug: string | null;
  plays: number;
  /** Shows since its last play. */
  currentGap: number;
  /** Its longest gap before this one. */
  longestBefore: number;
  lastPlayed: string;
};

/**
 * Originals played at least GONE_MIN_PLAYS times whose current gap is already
 * longer than any gap before it: songs gone longer than they have ever been
 * gone. Longest current gap first.
 */
export async function goneLongerThanEver(): Promise<GoneRow[]> {
  return cachedQuery("goneLongerThanEver", [GONE_MIN_PLAYS], async () => {
    return allRows(await db.execute(sql`
      with ${showSeq()},
      agg as (
        select song_id, count(*)::int as plays, max(gap) as longest_before,
               (select max(seq) from show_seq) - max(seq) as current_gap,
               max(show_date)::text as last_played
        from gapped group by song_id
      )
      select so.name, so.slug, a.plays, a.current_gap, a.longest_before, a.last_played
      from agg a join songs so on so.song_id = a.song_id
      where ${SONGLIKE_ORIGINAL}
        and a.plays >= ${GONE_MIN_PLAYS}
        and a.current_gap > a.longest_before
      order by a.current_gap desc, a.plays desc, lower(so.name)
    `)).map((r) => ({
      name: String(r.name),
      slug: strOrNull(r.slug),
      plays: num(r.plays),
      currentGap: num(r.current_gap),
      longestBefore: num(r.longest_before),
      lastPlayed: String(r.last_played),
    }));
  }, { varyByToday: true });
}

export type UpcomingTour = {
  tourId: number;
  name: string;
  /** Every show filed under the tour, played or not. */
  shows: number;
  /** Of those, the ones dated before today. */
  played: number;
  firstDate: string;
  lastDate: string;
  /** Where its first show still to come is. */
  nextCity: string | null;
  nextState: string | null;
  nextCountry: string | null;
};

/**
 * The tour of the first show still to come that belongs to one. elgoose's
 * "Not Part of a Tour" pseudo-tour is the absence of a tour (see shows.ts), so
 * it never counts. Null when no announced show is on a tour.
 */
export async function getUpcomingTour(): Promise<UpcomingTour | null> {
  return cachedQuery("getUpcomingTour", [], async () => {
    const [r] = allRows(await db.execute(sql`
      with next_tour_show as (
        select s.tour_id, s.venue_id
        from shows s join tours t on t.tour_id = s.tour_id
        where s.show_date > ${today()} and t.name <> 'Not Part of a Tour'
        order by s.show_date, coalesce(s.show_order, 1), s.show_id
        limit 1
      )
      select t.tour_id, t.name,
             count(*)::int as shows,
             count(*) filter (where s.show_date < ${today()})::int as played,
             min(s.show_date)::text as first_date,
             max(s.show_date)::text as last_date,
             v.city, v.state, v.country
      from next_tour_show n
      join tours t on t.tour_id = n.tour_id
      join shows s on s.tour_id = n.tour_id
      left join venues v on v.venue_id = n.venue_id
      group by t.tour_id, t.name, v.city, v.state, v.country
    `));
    if (!r) return null;
    return {
      tourId: num(r.tour_id),
      name: String(r.name),
      shows: num(r.shows),
      played: num(r.played),
      firstDate: String(r.first_date),
      lastDate: String(r.last_date),
      nextCity: strOrNull(r.city),
      nextState: strOrNull(r.state),
      nextCountry: strOrNull(r.country),
    };
  }, { varyByToday: true });
}
