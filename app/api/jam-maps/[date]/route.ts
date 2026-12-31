import { NextResponse } from "next/server";
import { getDateJamMaps } from "@/lib/queries/jam-maps";

/**
 * The measured jam starts for one date, for the Yeti player. The shape and the
 * rules are docs/ear/CONTRACT.md's: only maps at or above the confidence
 * floor, 200 with an empty list when there are none, 400 for a malformed date.
 */

/** Maps change when an import runs, so Vercel's CDN may hold an answer a while. */
const HEADERS = { "cache-control": "no-store", "vercel-cdn-cache-control": "max-age=300" } as const;

/** A real calendar date: Postgres refuses 2026-02-30, so it must not get there. */
function isCalendarDate(d: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || d.startsWith("0000")) return false;
  const t = new Date(`${d}T00:00:00Z`);
  return !Number.isNaN(t.getTime()) && t.toISOString().slice(0, 10) === d;
}

export async function GET(_req: Request, { params }: { params: Promise<{ date: string }> }) {
  const { date } = await params;
  if (!isCalendarDate(date)) {
    return NextResponse.json({ error: "date must be YYYY-MM-DD" }, { status: 400 });
  }
  return NextResponse.json({ date, maps: await getDateJamMaps(date) }, { headers: HEADERS });
}
