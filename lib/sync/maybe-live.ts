import { eq, sql } from "drizzle-orm";
import { db } from "@/db/client";
import * as schema from "@/db/schema";
import type { AppDb } from "@/db/schema";
import { createElgooseClient } from "@/lib/elgoose/client";
import type { ElgooseClient } from "@/lib/elgoose/types";
import { liveCandidateDate } from "@/lib/live";
import { runLiveSync, type LiveSyncSummary } from "./live";
import { CATALOG_TAG, cachedQuery, revalidateLiveShow, showDateTag } from "@/lib/queries/cache";

export interface LiveStatus {
  live: boolean;
  date?: string;
  claimed?: boolean;
  /** This deployment may not write, so it read the show and pulled nothing. */
  readOnly?: boolean;
  summary?: LiveSyncSummary;
  error?: string;
}

/**
 * Whether this deployment may run the live pull, which writes the setlist and
 * the debounce claim.
 *
 * Vercel scopes `DATABASE_URL` to Preview *and* Production, and both resolve to
 * the same production database, so a preview that pulled would write into it
 * from code nobody has reviewed. Only production pulls, and on Vercel this
 * fails closed: an env it doesn't recognize is read-only. Same polarity as
 * `scripts/migrate-gate.ts`.
 *
 * Off Vercel (`VERCEL` unset: `npm run dev`, tests) this is inert, so a local
 * dev server keeps pulling into whatever database `.env` names.
 */
export function liveSyncWrites(env: Record<string, string | undefined>): boolean {
  if (!env.VERCEL) return true;
  return env.VERCEL_ENV === "production";
}

/** Minimum seconds between elgoose pulls, no matter how many visitors. */
const DEBOUNCE_SECONDS = 60;

/**
 * An error's message plus its cause's. drizzle reports a failed statement as
 * "Failed query: …" and keeps the database's reason (a refused connection, a
 * violated constraint) on `cause` — the half a log reader actually needs.
 */
function describeError(e: unknown): string {
  if (!(e instanceof Error)) return String(e);
  const cause = e.cause instanceof Error ? e.cause.message : null;
  return cause ? `${e.message} — ${cause}` : e.message;
}

function claimRows(result: unknown): unknown[] {
  return Array.isArray(result) ? result : ((result as { rows?: unknown[] }).rows ?? []);
}

/**
 * Refresh tonight's setlist if — and only if — a show could be live right now.
 * Called from show-page renders (fire-and-forget via `after()`) and the
 * /api/live endpoint, so freshness is visitor-driven: while anyone watches,
 * the page keeps re-syncing itself; when nobody does, nothing runs.
 *
 * Concurrency: a single-row atomic claim on live_sync_state.last_run_at lets
 * exactly one caller per DEBOUNCE_SECONDS window do the elgoose pull; everyone
 * else returns immediately. A crash after a claim just skips one window.
 * Never throws — a failed live refresh must never take down a page render.
 */
export async function maybeLiveSync(deps?: {
  db?: AppDb;
  now?: Date;
  client?: ElgooseClient;
  env?: Record<string, string | undefined>;
}): Promise<LiveStatus> {
  const d = (deps?.db ?? db) as AppDb;
  const date = liveCandidateDate(deps?.now ?? new Date());
  if (!date) return { live: false };
  try {
    // Only sync dates we know have a show — elgoose pre-seeds the schedule,
    // so the nightly sync has tonight's row long before doors. Cached: the live
    // window opens every afternoon, show or not, and this is asked on every
    // /api/live miss. Tagged like the show's own rows, so the nightly sync and
    // each live pull drop it with them.
    const known = await cachedQuery("liveKnownShow", [date], () =>
      d.select({ id: schema.shows.showId }).from(schema.shows)
        .where(eq(schema.shows.showDate, date)).limit(1),
    { tags: [CATALOG_TAG, showDateTag(date)] });
    if (known.length === 0) return { live: false, date };
    // A preview still reports the show as live, so its open tabs keep
    // refreshing and pick up what production's pulls write.
    if (!liveSyncWrites(deps?.env ?? process.env)) return { live: true, date, readOnly: true };

    const claimed = claimRows(await d.execute(sql`
      insert into live_sync_state (id, last_run_at, last_date)
      values (1, now(), ${date})
      on conflict (id) do update set last_run_at = now(), last_date = ${date}
      where live_sync_state.last_run_at is null
         or live_sync_state.last_run_at < now() - make_interval(secs => ${DEBOUNCE_SECONDS})
      returning id
    `));
    if (claimed.length === 0) return { live: true, date, claimed: false };

    const ua = process.env.ELGOOSE_USER_AGENT;
    const client = deps?.client ?? createElgooseClient(ua ? { userAgent: ua } : {});
    const summary = await runLiveSync({ client, db: d, date });
    await d.execute(sql`update live_sync_state set last_summary = ${JSON.stringify(summary)} where id = 1`);
    // The pull is done and recorded; dropping the cache is a courtesy on top of
    // it. Inside the outer try, a dropped socket here (the pool closes idle
    // connections after 20s and the elgoose fetch can outlast that) would report
    // a sync that in fact succeeded as an error, with the debounce window
    // already claimed so nothing retries for a minute.
    try {
      const ids = (await d.select({ id: schema.shows.showId }).from(schema.shows)
        .where(eq(schema.shows.showDate, date))).map((r) => r.id);
      await revalidateLiveShow(date, ids);
    } catch (e) {
      console.warn(`[live] ${date} synced, but its cache was not dropped: ${e instanceof Error ? e.message : String(e)}`);
    }
    return { live: true, date, claimed: true, summary };
  } catch (e) {
    return { live: true, date, error: describeError(e) };
  }
}
