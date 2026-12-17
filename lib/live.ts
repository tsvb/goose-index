import { etParts } from "./today";

function prevDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  dt.setUTCDate(dt.getUTCDate() - 1);
  return dt.toISOString().slice(0, 10);
}

/**
 * The show date that could be on stage right now, or null outside the window.
 * elgoose show dates are the venue-local calendar date; Goose tours the US, so
 * Eastern Time anchors a generous window — from 3pm ET on the show date until
 * 4am ET the next morning (a 10pm Pacific encore is only 1am ET). Inside the
 * window the sync is a cheap idempotent no-op unless data actually changed,
 * so the width costs nothing.
 */
export function liveCandidateDate(now: Date): string | null {
  const { date, hour } = etParts(now);
  if (hour >= 15) return date;
  if (hour < 4) return prevDate(date);
  return null;
}

/**
 * Where a show date stands on the site's clock: still to come, tonight, or
 * gone. Tonight is today's ET date plus the live window's tail, so at 1am ET
 * last night's show is still tonight's (a 10pm Pacific encore).
 *
 * Copy about a show with no setlist reads from this. "Check back soon" is true
 * tonight; on a night from 2017 that nobody logged it is a promise the data
 * can't keep, and on a show months away the setlist isn't late, the show just
 * hasn't been played.
 */
export type ShowTense = "upcoming" | "tonight" | "past";

export function showTense(date: string, now: Date = new Date()): ShowTense {
  const today = etParts(now).date;
  if (date === today || date === liveCandidateDate(now)) return "tonight";
  return date > today ? "upcoming" : "past";
}
