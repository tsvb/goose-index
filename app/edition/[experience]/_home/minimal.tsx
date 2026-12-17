import Link from "@/app/_components/link";
import { Container } from "@/app/_components/container";
import { Doc, MetaTable, ShowTable, DocSection } from "@/app/_components/doc";
import { compact, formatLongDate, formatShortDate, locationLine, showHref, songHref } from "@/lib/queries/format";
import { OVERDUE_MIN_PLAYS, RARITY_MAX_PLAYS } from "@/lib/queries/songs";
import { momentTitle, runSummary } from "@/lib/home";
import { catalogSplit } from "../stats/hub";
import { GONE_HEADING, goneNote } from "./gone";
import { GONE_LINES, type HomeData } from "./data";

/*
 * 1.0's Home: the same answer as the other editions, as a plain document —
 * a table where 2.0 and 3.0 draw a chart, and every reading in words.
 */

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function MinimalHome({ d }: { d: HomeData }) {
  const split = catalogSplit(d.catalog, RARITY_MAX_PLAYS);
  const { debuts, returns } = d.runSongs;
  const days = d.moment.kind === "on-tour" || d.moment.kind === "between-tours" ? d.moment.days : null;
  return (
    <Container className="py-8">
      <Doc>
        <h1>Goose Index</h1>
        <p>
          Every Goose show{d.firstYear ? ` since ${d.firstYear}` : ""}: what they played, what’s gone missing, and
          what’s coming up. Setlist data from{" "}
          <a href="https://elgoose.net" target="_blank" rel="noreferrer">
            elgoose.net
          </a>
          .
        </p>
        <MetaTable
          rows={[
            { k: "Now", v: capital(momentTitle(d.moment)) },
            ...(d.tonight.length > 0
              ? [{
                  k: "Tonight",
                  v: (
                    <>
                      {d.tonight.map((s, i) => {
                        const loc = locationLine(s.city, s.state, s.country);
                        return (
                          <span key={s.showId}>
                            {i > 0 ? " · " : ""}
                            <Link href={showHref(s.date, s.order)}>
                              {s.venue ?? "Unknown venue"}
                              {loc ? `, ${loc}` : ""}
                            </Link>
                          </span>
                        );
                      })}
                      {" — the setlist will appear live"}
                    </>
                  ),
                }]
              : []),
            ...(d.tonight.length === 0 && d.next
              ? [{
                  k: "Next show",
                  v: (
                    <>
                      <Link href={showHref(d.next.date, d.next.order)}>{d.next.venue ?? "Unknown venue"}</Link>
                      {`, ${[locationLine(d.next.city, d.next.state, d.next.country), formatLongDate(d.next.date)].filter(Boolean).join(", ")}`}
                      {days != null ? ` (${days === 1 ? "tomorrow" : `in ${compact(days)} days`})` : ""}
                    </>
                  ),
                }]
              : []),
            ...(d.tonight.length === 0 && d.next && d.tour
              ? [{
                  k: "Tour",
                  v: (
                    <>
                      {d.tour.before}
                      <Link href={`/tours/${d.tour.tour.tourId}`}>{d.tour.tour.name}</Link>
                      {d.tour.after}
                    </>
                  ),
                }]
              : []),
          ]}
        />

        {d.run.length > 0 && (
          <DocSection title="Where it left off">
            <p>{runSummary(d.run)}</p>
            <ShowTable shows={d.run} />
            {returns.length > 0 && (
              <p>
                Back after a long gap:{" "}
                {returns.slice(0, 6).map((r, i) => (
                  <span key={`${r.showId}-${r.slug ?? r.name}`}>
                    {i > 0 ? "; " : ""}
                    <Link href={songHref(r)}>{r.name}</Link> (first in {compact(r.gap)} shows)
                  </span>
                ))}
                .
              </p>
            )}
            {debuts.length > 0 && (
              <p>
                {debuts.length === 1 ? "Debut" : "Debuts"}:{" "}
                {debuts.map((x, i) => (
                  <span key={`${x.showId}-${x.slug ?? x.name}`}>
                    {i > 0 ? ", " : ""}
                    <Link href={songHref(x)}>{x.name}</Link>
                  </span>
                ))}
                .
              </p>
            )}
          </DocSection>
        )}

        <DocSection title={GONE_HEADING}>
          <p>{goneNote(d.gone, GONE_LINES)}</p>
          {d.gone.length > 0 && (
            <div className="overflow-x-auto">
              <table className="doc-table">
                <thead>
                  <tr>
                    <th>Song</th>
                    <th className="num">Plays</th>
                    <th className="num">Gap now</th>
                    <th className="num">Longest before</th>
                  </tr>
                </thead>
                <tbody>
                  {d.gone.slice(0, GONE_LINES).map((r) => (
                    <tr key={r.slug ?? r.name}>
                      <td>
                        <Link href={songHref(r)}>{r.name}</Link>
                        <br />
                        <small>last {formatShortDate(r.lastPlayed)}</small>
                      </td>
                      <td className="num">{compact(r.plays)}</td>
                      <td className="num">{compact(r.currentGap)}</td>
                      <td className="num">{compact(r.longestBefore)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p>
            <Link href="/stats/current-gaps">Most overdue</Link> ranks every song played {OVERDUE_MIN_PLAYS} or more times
            by its current gap.
          </p>
        </DocSection>

        {d.debuts && (
          <DocSection title={d.debuts.heading}>
            <p>{[d.debuts.sentence, d.debuts.textNote].filter(Boolean).join(" ")}</p>
            <table className="doc-table">
              <thead>
                <tr>
                  <th>Year</th>
                  <th className="num">Debuts</th>
                </tr>
              </thead>
              <tbody>
                {d.debuts.byYear.map((y) => (
                  <tr key={y.year}>
                    <td>
                      {y.year}
                      {y.year === d.thisYear ? " (so far)" : ""}
                    </td>
                    <td className="num">{compact(y.count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              <Link href="/stats/debuts">Every debut</Link>
            </p>
          </DocSection>
        )}

        {split && (
          <DocSection title="How much of the catalog carries the nights?">
            <p>
              The top {compact(split.head.songs)} songs account for half of all plays.{" "}
              {compact(split.tail.songs)} of the {compact(split.songs)} songs played have been played {RARITY_MAX_PLAYS}{" "}
              times or fewer. <Link href="/stats">All the stats</Link>
            </p>
          </DocSection>
        )}

        {d.onThisDay.length > 0 && (
          <DocSection title={`On This Day (${d.todayLabel})`}>
            <ShowTable shows={d.onThisDay.slice(0, 6)} />
          </DocSection>
        )}
        {d.upcoming.length > 0 && (
          <DocSection title="Upcoming">
            <ShowTable shows={d.upcoming} />
          </DocSection>
        )}
        <DocSection title="Browse">
          <p>
            <Link href="/shows">All shows</Link> · <Link href="/songs">Songs</Link> · <Link href="/stats">Stats</Link> ·{" "}
            <Link href="/venues">Venues</Link> · <Link href="/tours">Tours</Link> ·{" "}
            <Link href="/on-this-day">On This Day</Link>
          </p>
        </DocSection>
      </Doc>
    </Container>
  );
}
