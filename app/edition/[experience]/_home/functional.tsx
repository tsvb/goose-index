import Link from "@/app/_components/link";
import { Container } from "@/app/_components/container";
import { SearchBox } from "@/app/_components/search-box";
import { SectionRule, Ledger, LedgerEntry, TonightEntry, Figure } from "@/app/_components/forms";
import { DebutColumns } from "@/app/_components/debut-columns";
import { chromeLink } from "@/app/_components/page-chrome";
import { clsx } from "@/app/_components/clsx";
import { compact, songHref } from "@/lib/queries/format";
import { momentTitle, runSummary } from "@/lib/home";
import { CatalogProfile } from "../stats/catalog-profile";
import { GONE_HEADING, GoneLegend, GoneRows, goneNote } from "./gone";
import { GONE_LINES, type HomeData } from "./data";
import { TourSentence } from "./tour-sentence";

/*
 * 2.0's Home: the same answer as 3.0's — the calendar, where the band left
 * off, what has gone missing, two findings, then the lists — set in the
 * almanac's ledger and pen rules instead of Yeti's material.
 */

/** Same cut as the /stats hub's profile: its head bracket names this many. */
const MOST_PLAYED_TOP = 100;

const subhead = "font-display text-[1.05rem] font-semibold leading-snug text-ink";

export function FunctionalHome({ d }: { d: HomeData }) {
  const days = d.moment.kind === "on-tour" || d.moment.kind === "between-tours" ? d.moment.days : null;
  return (
    <>
      <section>
        <Container className="pt-12 pb-4 sm:pt-16">
          <h1 className="max-w-3xl font-display text-[1.7rem] font-semibold leading-tight tracking-tight text-ink sm:text-4xl">
            Goose Index
          </h1>
          <p className="mt-3 max-w-xl text-[0.95rem] leading-relaxed text-muted">
            Every Goose show{d.firstYear ? ` since ${d.firstYear}` : ""}: what they played, what’s gone missing, and
            what’s coming up.
          </p>
          <div className="mt-6 max-w-xl">
            <SearchBox size="full" />
          </div>
        </Container>
      </section>

      <Container>
        {/* ---- The calendar ---- */}
        <section className="pt-8">
          <SectionRule title={momentTitle(d.moment)} seed="moment" />
          {d.tonight.length > 0 ? (
            <Ledger seed="tonight-ledger">
              {d.tonight.map((s) => (
                <TonightEntry key={s.showId} show={s} />
              ))}
            </Ledger>
          ) : d.next ? (
            <div className="grid gap-x-10 gap-y-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
              <div className="min-w-0">
                <Ledger seed="next-ledger">
                  <LedgerEntry show={d.next} />
                </Ledger>
                {d.tour && <TourSentence line={d.tour} className="mt-1" />}
              </div>
              {days != null && <Figure value={compact(days)} label={`${days === 1 ? "day" : "days"} from today`} />}
            </div>
          ) : (
            <p className="py-2.5 text-[0.9rem] text-muted">No upcoming shows are listed.</p>
          )}
        </section>

        {/* ---- Where it left off + gone longer than ever ---- */}
        <div className="grid gap-x-12 gap-y-10 pt-10 lg:grid-cols-2">
          {d.run.length > 0 && (
            <section className="min-w-0">
              <h3 className={subhead}>Where it left off</h3>
              <p className="mt-0.5 text-[0.85rem] text-muted">{runSummary(d.run)}</p>
              <div className="mt-2">
                <Ledger seed="run-ledger">
                  {/* The line above names the room, so each row is its night. */}
                  {d.run.map((s) => (
                    <LedgerEntry key={s.showId} show={s} context="venue" />
                  ))}
                </Ledger>
              </div>
              <RunSongs d={d} />
            </section>
          )}
          <section className="min-w-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h3 className={subhead}>{GONE_HEADING}</h3>
              <Link href="/stats/current-gaps" className={clsx("shrink-0 text-[0.75rem] lowercase", chromeLink)}>
                most overdue →
              </Link>
            </div>
            <p className="mt-1 text-[0.85rem] leading-relaxed text-muted">{goneNote(d.gone, GONE_LINES)}</p>
            {d.gone.length > 0 && <GoneLegend />}
            <GoneRows rows={d.gone} lines={GONE_LINES} />
          </section>
        </div>

        {/* ---- Two findings ---- */}
        <div className="grid gap-x-12 gap-y-10 pt-12 lg:grid-cols-2">
          {d.debuts && (
            <section className="min-w-0">
              <SectionRule cased title={d.debuts.heading} href="/stats/debuts" linkLabel="every debut →" seed="home-debuts" />
              <p className="mt-2 text-[0.85rem] leading-relaxed text-muted">{[d.debuts.sentence, d.debuts.chartNote].filter(Boolean).join(" ")}</p>
              <div className="mt-4">
                <DebutColumns data={d.debuts.byYear} thisYear={d.thisYear} height={64} />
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
              <div className="mt-3">
                <CatalogProfile plays={d.catalog} topN={MOST_PLAYED_TOP} />
              </div>
            </section>
          )}
        </div>

        {/* ---- On this day + upcoming ---- */}
        <div className="grid gap-x-12 gap-y-10 pt-12 pb-16 lg:grid-cols-2">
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
                  <LedgerEntry key={s.showId} show={s} />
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

/** The run's long-gap returns and debuts, as two plain lines. */
function RunSongs({ d }: { d: HomeData }) {
  const { debuts, returns } = d.runSongs;
  const yearDebuts = d.debuts?.byYear.find((y) => y.year === d.debuts?.year)?.count ?? 0;
  return (
    <div className="mt-3 space-y-2 text-[0.85rem]">
      {returns.length > 0 && (
        <p>
          <span className="text-muted">back after a long gap: </span>
          {returns.slice(0, 6).map((r, i) => (
            <span key={`${r.showId}-${r.slug ?? r.name}`}>
              {i > 0 && ", "}
              <Link href={songHref(r)} className="text-ink underline-offset-4 hover:underline">
                {r.name}
              </Link>{" "}
              <span className="font-mono text-[0.75rem] text-faint">first in {compact(r.gap)} shows</span>
            </span>
          ))}
        </p>
      )}
      {debuts.length > 0 && (
        <p>
          <span className="text-muted">
            {compact(debuts.length)} {debuts.length === 1 ? "debut" : "debuts"}
            {yearDebuts > debuts.length ? `, of the year’s ${compact(yearDebuts)}` : ""}:{" "}
          </span>
          {debuts.map((x, i) => (
            <span key={`${x.showId}-${x.slug ?? x.name}`}>
              {i > 0 && ", "}
              <Link href={songHref(x)} className="text-ink underline-offset-4 hover:underline">
                {x.name}
              </Link>
            </span>
          ))}
        </p>
      )}
    </div>
  );
}
