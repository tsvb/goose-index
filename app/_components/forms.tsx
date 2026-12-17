import Link from "@/app/_components/link";
import { Children } from "react";
import { PenRule } from "./pen";
import { clsx } from "./clsx";
import { ShowSquare } from "./yeti";
import { chromeLink } from "./page-chrome";
import { showHref, dateParts, locationLine } from "@/lib/queries/format";
import { showTense } from "@/lib/live";
import type { ShowSummary } from "@/lib/queries/shows";

/** Section heading over the pen's strong rule. Chrome is lowercase; a heading
 * that is a question someone asks (the home page's findings) is `cased`, set
 * as written. */
export function SectionRule({
  title,
  href,
  linkLabel = "see all",
  seed,
  cased = false,
}: {
  title: React.ReactNode;
  href?: string;
  linkLabel?: string;
  seed: string;
  cased?: boolean;
}) {
  return (
    <div className="section-rule mb-1">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className={clsx("section-rule-title text-[0.8rem] font-semibold text-ink", !cased && "lowercase")}>{title}</h2>
        {href && (
          <Link href={href} className={clsx("shrink-0 text-[0.75rem] lowercase", chromeLink)}>
            {linkLabel}
          </Link>
        )}
      </div>
      <PenRule seed={seed} className="mt-1" />
    </div>
  );
}

/** The ledger: entries separated by faint pen rules. The strong head rule
 * belongs to SectionRule, so a ledger composes under any heading. Each row
 * carries the `ledger-row` hook unconditionally — a stable class the almanac
 * themes can rule (functional zebra-stripes it in globals.css); fancy and
 * minimal leave it bare, so no markup forks by experience. */
export function Ledger({ children, seed }: { children: React.ReactNode; seed: string }) {
  const items = Children.toArray(children);
  return (
    <div>
      {items.map((child, i) => (
        <div key={i} className="ledger-row">
          {i > 0 && <PenRule seed={`${seed}-${i}`} strength="faint" />}
          {child}
        </div>
      ))}
    </div>
  );
}

/** One show, one line. The whole row is the link; hover underlines the
 * display slot. A missing location reads nil ("—") over zero, per copy rule 1;
 * a missing setlist says so in words, because a run of dashes down the latest
 * shows reads as a broken sync rather than data that hasn't landed yet. Only a
 * show still to come, or tonight's, says "yet": a past night nobody logged
 * reads "no setlist", not a promise. */
/** `square` (3.0 only): the row leads with the show's square, its Bandcamp
 *  cover or the small date tile, and the date moves under the venue. */
export function LedgerEntry({
  show,
  context,
  square = false,
}: {
  show: ShowSummary;
  context?: "venue" | "tour";
  square?: boolean;
}) {
  const dp = dateParts(show.date);
  const loc = locationLine(show.city, show.state, show.country);
  const onVenue = context === "venue";
  const withSquare = square && !onVenue;
  const month = dp.month.slice(0, 3).toLowerCase();
  const display = onVenue ? `${month} ${dp.day}, ${dp.year}` : (show.venue ?? "Unknown venue");
  const sub = onVenue
    ? (show.tour ?? dp.weekday.toLowerCase())
    : withSquare
      ? [`${month} ${dp.day}, ${dp.year}`, loc].filter(Boolean).join(" · ")
      : loc;
  return (
    <Link
      href={showHref(show.date, show.order)}
      className={clsx(
        "ledger-entry group grid gap-x-4 py-2.5",
        withSquare ? "items-center" : "items-baseline",
        onVenue ? "grid-cols-[1fr_auto]" : withSquare ? "grid-cols-[58px_1fr_auto]" : "grid-cols-[5.6rem_1fr_auto]",
      )}
    >
      {withSquare && <ShowSquare iso={show.date} artId={show.artId} className="yeti-tile-sm w-[58px]" />}
      {!onVenue && !withSquare && (
        <span className="shrink-0">
          <span className="ledger-date block font-mono text-[0.8rem] text-steel">{`${month} ${dp.day}`}</span>
          <span className="block font-mono text-[0.62rem] lowercase text-faint">
            {dp.weekday.slice(0, 3).toLowerCase()} · {dp.year}
          </span>
        </span>
      )}
      <span className="min-w-0">
        <span className="ledger-title block truncate text-[0.95rem] text-ink underline-offset-4 group-hover:underline">
          {display}
        </span>
        <span className="block truncate text-[0.8rem] text-muted">{sub || "—"}</span>
      </span>
      <span className="text-right font-mono text-[0.7rem] text-faint">
        {context !== "tour" && !onVenue && show.tour && (
          <span className="mb-0.5 hidden max-w-[14rem] truncate sm:block">{show.tour}</span>
        )}
        <span className="block">
          {show.songCount > 0 ? `${show.songCount} songs` : showTense(show.date) === "past" ? "no setlist" : "no setlist yet"}
          {show.hasNotes && <span className="ml-2 text-spruce">notes</span>}
        </span>
      </span>
    </Link>
  );
}

/** Tonight's show: the hand marks now. The dot is the site's one motion. */
export function TonightEntry({ show }: { show: ShowSummary }) {
  const loc = locationLine(show.city, show.state, show.country);
  return (
    <Link
      href={showHref(show.date, show.order)}
      className="ledger-entry tonight-entry group grid grid-cols-[5.6rem_1fr_auto] items-baseline gap-x-4 py-2.5"
    >
      <span className="flex items-center gap-1.5 font-mono text-[0.8rem] lowercase text-ember">
        tonight
        <span
          aria-hidden
          className="inline-block h-[0.45em] w-[0.45em] rounded-full bg-hand animate-pulse motion-reduce:animate-none"
        />
        {show.order != null && <span className="text-faint">· {show.order}</span>}
      </span>
      <span className="min-w-0">
        <span className="ledger-title block truncate text-[0.95rem] text-ink underline-offset-4 group-hover:underline">
          {show.venue ?? "Unknown venue"}
        </span>
        <span className="block truncate text-[0.8rem] text-muted">{loc || "—"}</span>
      </span>
      <span className="text-right font-mono text-[0.7rem] lowercase text-faint">
        the setlist will appear live
      </span>
    </Link>
  );
}

/** One line of the contents: where a reader can go, and how much is there. */
export function ContentsRow({ href, label, sub }: { href: string; label: string; sub: string }) {
  return (
    <Link href={href} className="contents-row group flex items-baseline justify-between gap-4 py-2">
      <span className="contents-label lowercase text-ink underline-offset-4 group-hover:underline">{label}</span>
      <span className="text-right text-[0.8rem] text-muted">{sub}</span>
    </Link>
  );
}

/** A figure: the number, then its name. */
export function Figure({ value, label, href }: { value: string; label: string; href?: string }) {
  const body = (
    <>
      <span className="figure-value text-[1.6rem] font-semibold leading-tight text-ink [font-variant-numeric:tabular-nums]">
        {value}
      </span>
      <span className={`figure-label text-[0.68rem] lowercase text-faint ${href ? "underline-offset-4 group-hover:underline" : ""}`}>
        {label}
      </span>
    </>
  );
  if (href) {
    return (
      <Link href={href} className="group flex flex-col">
        {body}
      </Link>
    );
  }
  return <span className="flex flex-col">{body}</span>;
}
