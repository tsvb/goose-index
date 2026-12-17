import Link from "@/app/_components/link";
import { Container } from "@/app/_components/container";
import { SearchBox } from "@/app/_components/search-box";
import { SectionRule, Ledger, LedgerEntry } from "@/app/_components/forms";
import { TonightPack } from "@/app/_components/tonight-pack";
import { Pack, ShowPoster, ShowSquare, PlainTag, posterRegion } from "@/app/_components/yeti";
import { DebutColumns } from "@/app/_components/debut-columns";
import { chromeLink } from "@/app/_components/page-chrome";
import { clsx } from "@/app/_components/clsx";
import { compact, dateParts, locationLine, showHref, songHref } from "@/lib/queries/format";
import { RARITY_MAX_PLAYS } from "@/lib/queries/songs";
import type { ShowSummary } from "@/lib/queries/shows";
import { momentTitle, runSummary, shortDay } from "@/lib/home";
import { CatalogAnswer } from "../stats/_hub";
import { GONE_HEADING, GoneLegend, GoneRows, goneNote } from "./gone";
import { TourSentence } from "./tour-sentence";
import { GONE_LINES, type HomeData } from "./data";

/*
 * 3.0's Home (Yeti): what's going on with Goose right now, answered by the
 * calendar first — the pack holds tonight's show, else the next one, else the
 * last — then where the band left off and what has gone missing, then two
 * findings, then the lists. Every number is read at render time.
 */

const subhead = "text-[1.15rem] font-black leading-snug text-ink";

export function FancyHome({ d }: { d: HomeData }) {
  return (
    <>
      <section>
        <Container className="pt-12 pb-2 sm:pt-16">
          <h1 className="max-w-3xl text-[2.6rem] font-black leading-[1.04] tracking-[-0.015em] text-ink sm:text-[3.25rem]">
            Goose Index
          </h1>
          <p className="mt-3 max-w-xl text-[1.02rem] leading-relaxed text-muted">
            Every Goose show{d.firstYear ? ` since ${d.firstYear}` : ""}: what they played, what’s gone missing, and
            what’s coming up.
          </p>
          <div className="mt-6 max-w-xl">
            <SearchBox size="full" />
          </div>
        </Container>
      </section>

      <Container>
        <section className="pt-10">
          <SectionRule title={momentTitle(d.moment)} seed="moment" />
          <div className="mt-6 grid gap-x-10 gap-y-10 min-[900px]:grid-cols-[300px_minmax(0,1fr)]">
            <MomentPack d={d} />
            <div className="min-w-0 space-y-10">
              <LeftOff d={d} />
              <section>
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <h3 className={subhead}>{GONE_HEADING}</h3>
                  <Link href="/stats/current-gaps" className={clsx("shrink-0 text-[0.85rem] lowercase", chromeLink)}>
                    most overdue →
                  </Link>
                </div>
                <p className="mt-1 text-[0.875rem] leading-relaxed text-muted">{goneNote(d.gone, GONE_LINES)}</p>
                {d.gone.length > 0 && <GoneLegend />}
                <GoneRows rows={d.gone} lines={GONE_LINES} />
              </section>
            </div>
          </div>
        </section>

        <div className="grid gap-x-12 gap-y-12 pt-14 md:grid-cols-2">
          {d.debuts && (
            <section className="min-w-0">
              <SectionRule cased title={d.debuts.heading} href="/stats/debuts" linkLabel="every debut →" seed="home-debuts" />
              <p className="mt-2 text-[0.875rem] leading-relaxed text-muted">{[d.debuts.sentence, d.debuts.chartNote].filter(Boolean).join(" ")}</p>
              <div className="mt-5">
                <DebutColumns data={d.debuts.byYear} thisYear={d.thisYear} height={80} />
              </div>
            </section>
          )}
          {d.catalog.length > 0 && (
            <section className="min-w-0">
              <SectionRule
                cased
                title="How much of the catalog carries the nights?"
                href="/stats"
                linkLabel="all the stats →"
                seed="home-catalog"
              />
              <CatalogAnswer plays={d.catalog} tailMax={RARITY_MAX_PLAYS} plain />
            </section>
          )}
        </div>

        <div className="grid gap-x-12 gap-y-12 pt-14 pb-16 md:grid-cols-2">
          {d.onThisDay.length > 0 && (
            <section className="min-w-0">
              <SectionRule
                title={`on this day · ${d.todayLabel}`}
                seed="otd"
                href={d.onThisDay.length > 3 ? "/on-this-day" : undefined}
                linkLabel={`all ${d.onThisDay.length} shows`}
              />
              <Ledger seed="otd-ledger">
                {d.onThisDay.slice(0, 3).map((s) => (
                  <LedgerEntry key={s.showId} show={s} square />
                ))}
              </Ledger>
            </section>
          )}
          {d.upcoming.length > 0 && (
            <section className="min-w-0">
              <SectionRule title="upcoming shows" seed="upcoming" href="/shows" linkLabel="every show →" />
              <Ledger seed="upcoming-ledger">
                {d.upcoming.map((s) => (
                  <LedgerEntry key={s.showId} show={s} />
                ))}
              </Ledger>
            </section>
          )}
        </div>
      </Container>
    </>
  );
}

/** The pack: never empty. Tonight's show; else the next show, with the days
 * to it; else, with nothing announced, the last show the band played. */
function MomentPack({ d }: { d: HomeData }) {
  if (d.tonight.length > 0) {
    return (
      <div className="grid content-start gap-6">
        {d.tonight.map((s) => (
          <TonightPack key={s.showId} show={s} multi={d.tonight.length > 1} />
        ))}
      </div>
    );
  }
  const show = d.next ?? d.run[0];
  if (!show) return null;
  const days = d.moment.kind === "on-tour" || d.moment.kind === "between-tours" ? d.moment.days : null;
  const loc = locationLine(show.city, show.state, show.country);
  return (
    <Pack
      className="max-w-[320px] self-start"
      art={<ShowPoster iso={show.date} city={show.city} region={posterRegion(show.state, show.country)} now={false} />}
    >
      <p className="text-[0.875rem] font-extrabold text-muted">
        {d.next ? "next show" : "last show"} · {shortDay(show.date)}
      </p>
      <p className="mt-0.5 text-[1.4rem] font-black leading-tight tracking-[-0.01em]">
        <Link href={showHref(show.date, show.order)} className="text-ink underline-offset-4 hover:underline">
          {show.venue ?? "Unknown venue"}
        </Link>
      </p>
      <p className="mt-0.5 text-[0.875rem] text-muted">
        {[loc || null, show.tour ?? "not part of a tour"].filter(Boolean).join(" · ")}
      </p>
      {days != null && (
        <p className="mt-3.5 flex items-baseline gap-2">
          <span className="text-[2.6rem] font-black leading-none tracking-[-0.03em] text-ink [font-variant-numeric:tabular-nums]">
            {compact(days)}
          </span>
          <span className="text-[0.95rem] font-extrabold text-muted">{days === 1 ? "day" : "days"} from today</span>
        </p>
      )}
      {!d.next && <p className="mt-3 text-[0.875rem] text-muted">No upcoming shows are listed.</p>}
      {d.next && d.tour && <TourSentence line={d.tour} className="mt-3.5 border-t border-line pt-3" />}
    </Pack>
  );
}

/** Where it left off: the last run's nights, then the songs that came back
 * after a long gap and the songs played for the first time. */
function LeftOff({ d }: { d: HomeData }) {
  if (d.run.length === 0) return null;
  const { debuts, returns } = d.runSongs;
  const debutsIn = (s: ShowSummary) => debuts.filter((x) => x.showId === s.showId).length;
  const yearDebuts = d.debuts?.byYear.find((y) => y.year === d.debuts?.year)?.count ?? 0;
  return (
    <section>
      <h3 className={subhead}>Where it left off</h3>
      <p className="mt-0.5 text-[0.875rem] text-muted">{runSummary(d.run)}</p>
      <div className="mt-2.5 border-t border-line">
        {d.run.map((s) => (
          <RunRow key={s.showId} show={s} debuts={debutsIn(s)} />
        ))}
      </div>
      {returns.length > 0 && (
        <>
          <p className="mt-3.5 mb-1.5 text-[0.8rem] font-extrabold text-muted">back after a long gap</p>
          <ul className="flex flex-wrap gap-x-4 gap-y-2">
            {returns.slice(0, 6).map((r) => (
              <li key={`${r.showId}-${r.slug ?? r.name}`}>
                <Link href={songHref(r)} className="text-[0.95rem] font-extrabold text-ink underline-offset-4 hover:underline">
                  {r.name}
                </Link>{" "}
                <PlainTag>first in {compact(r.gap)} shows</PlainTag>
              </li>
            ))}
          </ul>
        </>
      )}
      {debuts.length > 0 && (
        <>
          <p className="mt-4 mb-1.5 text-[0.8rem] font-extrabold text-muted">
            {compact(debuts.length)} {debuts.length === 1 ? "debut" : "debuts"}
            {yearDebuts > debuts.length ? `, of the year’s ${compact(yearDebuts)}` : ""}
          </p>
          <ul className="flex flex-wrap gap-1.5">
            {debuts.map((x) => (
              <li key={`${x.showId}-${x.slug ?? x.name}`}>
                <Link
                  href={songHref(x)}
                  className="block whitespace-nowrap rounded-full bg-[var(--shelf)] px-2.5 py-0.5 text-[0.8rem] font-extrabold text-ink shadow-[inset_0_0_0_1px_var(--frost)] hover:bg-[var(--frost)]"
                >
                  {x.name}
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function RunRow({ show, debuts }: { show: ShowSummary; debuts: number }) {
  const dp = dateParts(show.date);
  const facts = [
    show.songCount > 0 ? `${compact(show.songCount)} songs` : "no setlist",
    debuts > 0 ? `${debuts} ${debuts === 1 ? "debut" : "debuts"}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <Link
      href={showHref(show.date, show.order)}
      className="ledger-entry group grid grid-cols-[48px_1fr_auto] items-center gap-x-3.5 border-b border-line py-2.5"
    >
      <ShowSquare iso={show.date} artId={show.artId} className="yeti-tile-sm w-12" />
      <span className="min-w-0">
        <span className="ledger-title block truncate text-ink underline-offset-4 group-hover:underline">
          {dp.weekday.slice(0, 3).toLowerCase()}, {dp.month.slice(0, 3).toLowerCase()} {dp.day}
        </span>
        <span className="block text-[0.8rem] text-muted">{facts}</span>
      </span>
      <span className="text-[0.8rem] text-muted">{show.songCount > 0 ? "setlist →" : "show →"}</span>
    </Link>
  );
}
