import type { ShowRow } from "../elgoose/types";

/**
 * elgoose sometimes holds the same show twice: two rows with one date, one
 * venue and one show number, where only one of them (or neither) ever got a
 * setlist. On the site that reads as a second show that day — a second page,
 * an "Also this day" link to an identical empty page, one more show in the
 * venue's and the year's counts.
 *
 * A row is treated as such a duplicate, and not held, only when all of this is
 * true:
 *   - another row has the same date, venue and show number;
 *   - the date is in the past (an upcoming two-show day has no setlists yet,
 *     and must not lose a show);
 *   - the row itself has no setlist and no title — it says nothing its twin
 *     doesn't.
 * Of a group, every row with a setlist is kept. If none has one, the lowest
 * show_id is kept.
 *
 * This is a guess about the source, made from its own fields. It keeps every
 * row that carries anything, so the worst case is a real but entirely
 * unlogged second show going unlisted until it gets a setlist.
 */
export function splitSourceDuplicates(
  shows: ShowRow[],
  hasSetlist: ReadonlySet<number>,
  today: string,
): { held: ShowRow[]; duplicates: ShowRow[] } {
  const groups = new Map<string, ShowRow[]>();
  for (const s of shows) {
    if (s.venueId == null || s.showDate >= today) continue;
    const key = `${s.showDate}|${s.venueId}|${s.showOrder ?? 1}`;
    const g = groups.get(key);
    if (g) g.push(s);
    else groups.set(key, [s]);
  }
  const drop = new Set<number>();
  for (const g of groups.values()) {
    if (g.length < 2) continue;
    const logged = g.filter((s) => hasSetlist.has(s.showId));
    // Nothing logged for any of them: one row still stands for the show.
    const keeper = logged.length ? null : g.reduce((a, b) => (a.showId <= b.showId ? a : b));
    for (const s of g) {
      if (hasSetlist.has(s.showId) || s.title != null || s === keeper) continue;
      drop.add(s.showId);
    }
  }
  return {
    held: shows.filter((s) => !drop.has(s.showId)),
    duplicates: shows.filter((s) => drop.has(s.showId)),
  };
}
