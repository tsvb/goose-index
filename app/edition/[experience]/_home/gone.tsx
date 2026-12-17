import Link from "@/app/_components/link";
import { compact, formatShortDate, songHref } from "@/lib/queries/format";
import { GONE_MIN_PLAYS, type GoneRow } from "@/lib/queries/home";

/*
 * "Which songs have been gone longer than ever?" for 2.0 and 3.0: each song's
 * current gap as a line against a tick at its longest gap before. One scale
 * for every row (the longest of either), so the lines compare down the list.
 * The gap reads in --gap-near, each edition's gap color (steel in 2.0, foil
 * in 3.0, where foil is elapsed time); the tick is the muted record.
 */

export const GONE_HEADING = "Which songs have been gone longer than ever?";

/** What the reading counts, said under the heading. */
export function goneNote(rows: GoneRow[], lines: number): string {
  const what = `Originals played ${GONE_MIN_PLAYS} or more times whose current gap is already longer than any gap before it. Gaps count shows with a setlist.`;
  if (rows.length === 0) return `${what} None qualifies right now.`;
  if (rows.length > lines) return `${what} The ${lines} longest of ${compact(rows.length)}.`;
  return what;
}

export function GoneLegend() {
  return (
    <p aria-hidden="true" className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[0.78rem] text-muted">
      <span className="inline-flex items-center gap-1.5">
        <i className="inline-block h-[3px] w-[18px] rounded-sm bg-[var(--gap-near)]" />
        shows since its last play
      </span>
      <span className="inline-flex items-center gap-1.5">
        <i className="inline-block h-3 w-[2px] rounded-sm bg-[var(--muted)]" />
        its longest gap before this one
      </span>
    </p>
  );
}

export function GoneRows({ rows, lines }: { rows: GoneRow[]; lines: number }) {
  const shown = rows.slice(0, lines);
  if (shown.length === 0) return null;
  const scale = Math.max(1, ...shown.map((r) => Math.max(r.currentGap, r.longestBefore)));
  const pct = (n: number) => `${((n / scale) * 100).toFixed(1)}%`;
  return (
    <ol className="home-gone mt-2 border-t border-line">
      {shown.map((r) => (
        <li
          key={r.slug ?? r.name}
          className="grid items-center gap-x-4 gap-y-1.5 border-b border-line py-3 sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)_7.5rem]"
        >
          <span className="min-w-0">
            <Link href={songHref(r)} className="ledger-title block truncate text-ink underline-offset-4 hover:underline">
              {r.name}
            </Link>
            <span className="block text-[0.78rem] text-muted">
              {compact(r.plays)} plays · last {formatShortDate(r.lastPlayed).toLowerCase()}
            </span>
          </span>
          <span
            role="img"
            aria-label={`${r.currentGap} shows since its last play; its longest gap before this was ${r.longestBefore}`}
            className="relative block h-4"
          >
            <span className="absolute inset-x-0 top-[7px] h-[2px] rounded-sm bg-[var(--line)]" />
            <span className="absolute left-0 top-[6.5px] h-[3px] rounded-sm bg-[var(--gap-near)]" style={{ width: pct(r.currentGap) }} />
            <span
              className="absolute top-[2px] h-3 w-[2px] rounded-sm bg-[var(--muted)]"
              style={{ left: `calc(${pct(r.longestBefore)} - 1px)` }}
            />
          </span>
          <span className="leading-tight sm:text-right">
            <b className="home-gone-gap text-[1.1rem] font-black text-[var(--gap-near)] [font-variant-numeric:tabular-nums]">
              {compact(r.currentGap)}
            </b>
            <span className="ml-2 text-[0.75rem] text-muted sm:ml-0 sm:block">longest before: {compact(r.longestBefore)}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}
