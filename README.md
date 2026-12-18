<div align="center">

<img src="app/icon.svg" width="72" alt="">

# Goose Index

**Every [Goose](https://www.goosetheband.com) show, every night.**
Setlists with segues and jams, songs, venues, tours — and statistics that don't overstate what the numbers say.

[**www.gooseindex.com**](https://www.gooseindex.com)

[![CI](https://github.com/tsvb/goose-index/actions/workflows/ci.yml/badge.svg)](https://github.com/tsvb/goose-index/actions/workflows/ci.yml)
[![Nightly sync](https://github.com/tsvb/goose-index/actions/workflows/sync.yml/badge.svg)](https://github.com/tsvb/goose-index/actions/workflows/sync.yml)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000?logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)
![Postgres](https://img.shields.io/badge/Postgres-Drizzle-4169E1?logo=postgresql&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

---

## The charts are the point

The statistics pages don't use a chart library. Every mark is hand-rolled SVG, because
**each question gets the form its number actually is**: a duration is drawn as a length, a
cycle as a dial, a level as a track with a threshold.

**The shelf**: originals gathering dust. The pink ring closes as the gap since the last play
grows (past a year it gets a halo); the disc inside is how big a song is. A big disc inside a
closed ring is a staple the band has stopped playing.

![Ten discs, each inside a pink ring that closes as the gap since the song's last play grows](docs/assets/shelf.png)

**Which night runs hottest?**: jams per show by weekday, read against the week's own mean.
Spoke *thickness* is how many shows stand behind each reading, because the hottest night
rested on far fewer shows than the busiest one when this was captured.

![A seven-spoke dial plotting each weekday's jams per show against the week's mean, with spoke thickness for sample size](docs/assets/dial.png)

**Deepest venues**: jam share is a level, so each room gets a track with a notch at 30%, and
the track turns yellow past it. The play counts stay in text underneath, so three hot shows
can't fake a deep room.

![Ten venue tracks, two of them past the 30% notch and lit yellow](docs/assets/venue-levels.png)

**The set as a strip**: each song is as wide as it is long, segued songs fuse into one
piece, and jams are yellow. The shape of a night is visible without reading twenty-four track
times.

![A set drawn as a strip of rounded pieces sized by duration, segued songs fused and jams in yellow, above the song list](docs/assets/setlist-strip.png)

*3.0, captured from [gooseindex.com](https://www.gooseindex.com) on 2026-12-18. The live pages
recompute nightly, so the readings above will have moved; see
[/stats/oracle](https://www.gooseindex.com/stats/oracle) for today's. 2.0 draws the same
readings as the tape deck they were first drawn for: cassette spools, a rotary dial with a
bezel, VU meters, a tape strip with a minute ruler.*

**The catalog**: the stats hub opens with how much of the catalog carries the nights, as two
aligned capsules (the songs, and the plays) split into the staples that carry half the plays,
the rest of the rotation, and the rarities' tail. (2.0 draws it as one stepped profile of every
song ranked by plays, with the half-way rank in yellow.) Each cut beneath it then shows its
first lines in the number's own form: a count as a length, a gap as a closing ring, debuts as
columns by year.

Three rules hold across all of them. **A change that breaks one is a bug, even if it renders.**

1. **Each question gets the form its number is.** Duration → length. Cycle → dial. Sequence →
   setlist notation. Level → a track with a threshold. Gap → a closing ring.
2. **Color means exactly one thing per section.** On The Shelf it means *how long since the
   last play*, which is why the disc never takes color and only the ring is lit. Ink follows
   significance: the song that most deserves your attention carries the most of it.
3. **A claim never travels without its evidence.** Skewed data is log-scaled (on 2026-12-18 the
   shelf's gaps ran from 118 to 1,526 days). Where the data is too thin to be honest about, the
   chart draws nothing rather than something misleading.

Six roles carry that color, and each keeps to one job everywhere on the site. The values are
3.0's (Yeti, dark only); 2.0 maps the same roles onto its own period palette.

| Role | 3.0 | Carries |
|---|---|---|
| `--steel` | slush `#9FABCE` | Field and structure. |
| `--hand` | sale yellow `#F2E27A` | The reading, now: marks only (a dot, a stroke), never running text. |
| `--ember` | sale yellow `#F2E27A` | Heat: jams, the level tracks past their notch, the hottest night; the yellow allowed as text (`--hand` never is). |
| `--foil` | foil pink `#FF8FC4` | Elapsed time: gap rings and overdue counts. Never a fill. (2.0 draws it as its ember.) |
| `--spruce` | snow `#E9EEF7` | Links (told apart by their underline), and the footnote marks that pair with them. |
| `--pencil` | slush `#9FABCE` | The human margin: captions, footnotes, the caveat channel. |

`--hand` on running text is the bug this split exists to catch. The contrast test
(`app/globals-contrast.test.ts`) holds `--hand` only to a mark's 3:1, and the tests for the
components that draw it (`forms`, `instrument`, `catalog-profile`) check that it never
arrives as `text-hand`.

The design record for 3.0, round by round, is
[`docs/design/2026-11-18-yeti-design.md`](docs/design/2026-11-18-yeti-design.md).

---

## What it does

![The home page between tours: a poster for the next show, the last run's setlists, debuts and long-gap returns, and the songs gone longer than ever](docs/assets/home.png)

| | |
|---|---|
| **Home** | What's going on with Goose right now: tonight's show, the tour in progress, or the gap between tours; where the band left off (its debuts and long-gap returns); the songs that have been gone longer than ever; what the year debuted. Every number is computed at render. |
| **Shows** | Every show, with full setlists (segues, jams, track times, footnotes) plus the set drawn as a length above them. In 3.0 a released night wears its Bandcamp cover (else a date tile), and a show without a setlist is printed as a gig poster. |
| **Songs** | Per-song history: every performance, gaps, debuts, bust-outs, covers. |
| **Stats** | Six cuts — Most Played, Rarities, Most Overdue, Debuts, Set Stats, and [Oracle](https://www.gooseindex.com/stats/oracle). |
| **Browse** | By venue, tour, year, and On This Day. Full-text search. |
| **Listen** | Each show links to nugs.net (straight to the recording when nugs has it, with Watch where there's video; otherwise a nugs search for the date), to its Bandcamp release when there is one, and can hand off to the [Yeti](https://github.com/tsvb/yeti) player. How the links resolve: [/listen-links](https://www.gooseindex.com/listen-links). |
| **Live** | While a show is on stage, the setlist re-pulls from elgoose and the page refreshes itself. |
| **Blog** | Notes from the desk. Markdown files in the repo, a bespoke engine ([`lib/blog/`](lib/blog)), full-post [RSS](https://www.gooseindex.com/blog/feed.xml). Authoring guide: [`docs/BLOG.md`](docs/BLOG.md). |

Scale, as of 2026-07-13: **823 shows** played (from 2014-09-27), **615 songs**, **592 venues**,
**7,504 performances**. These grow nightly — live counts are on [/stats](https://www.gooseindex.com/stats).

## Three editions

Every page renders in one of three editions, chosen from the gear in the header and remembered
per visitor:

| Edition | What you get |
|---|---|
| **3.0** | Charts, dark, rounded type — the look of [Yeti](https://github.com/tsvb/yeti), the same author's nugs.net player: night shelves, snow type, sale-yellow stickers, and one foil accent kept for elapsed time. The default. |
| **2.0** | Same charts, glossy skin — striped ledger rows, classic blue links, gel buttons; its own period-literal palette, independent of 3.0's values above. |
| **1.0** | Plain document, no charts. |

Each edition is one fixed look; there is no light/dark switch. 3.0 is dark only and uses the
system's rounded face where the browser has it (Safari), else the platform's own UI face — no
webfont, in any edition.

## Architecture

```
elgoose.net ──(nightly Action: npm run sync)────┐
nugs.net ────(nightly Action: import-nugs)──────┼──▶ Supabase Postgres ◀──(reads)── Vercel (Next.js) ──▶ visitors
Bandcamp ────(monthly Action: bandcamp.yml)─────┘
```

The web app **reads**, with one exception: while a show could be on stage, a page view on the
production deployment can trigger a debounced re-pull of tonight's setlist from elgoose (at most once a minute,
however many people are watching). Pages are cached HTML (ISR): `proxy.ts` puts the edition
in the path, so no page reads a cookie, and catalog queries sit in a one-hour data cache under
that. Most page loads never touch the database; a live show busts just that night's cache.
Every other write happens out of band in the Actions, and a failed live pull never fails a
page, so page loads never depend on elgoose, nugs or Bandcamp being up.

- **Next.js (App Router) + TypeScript** — server-rendered. No client-side charting library; every
  chart is SVG against role tokens, so it reskins with the edition.
- **Postgres + Drizzle** — a cached copy of the live-performance record.
- **Vitest** — the suite runs fully offline (fixtures + in-memory PGlite). No network, no database.
- **Vercel Web Analytics** — cookieless page views, on every edition.

<details>
<summary><b>Getting started</b></summary>

<br>

Needs Node 24 and Docker (or a native Postgres 16; [`docs/SETUP.md`](docs/SETUP.md) covers each machine).

```bash
npm install
npm run db:up        # local Postgres via docker compose
npm run db:migrate
npm run sync         # pull elgoose.net -> Postgres
npm run verify       # expect: VERIFY OK
npm run dev          # http://localhost:3000
```

Checks: `npm test` (offline) and `npm run typecheck`.

The band's liner notes ("From the coach's desk") and release covers come from Bandcamp via a
separate pipeline; the site works without them. Full detail in [`docs/SETUP.md`](docs/SETUP.md).

</details>

<details>
<summary><b>Deployment</b></summary>

<br>

Vercel (Next.js) reading from Supabase (managed Postgres). Full runbook in [`docs/DEPLOY.md`](docs/DEPLOY.md).
Two things worth knowing up front:

- **Production builds migrate before they build.** `vercel-build` runs `db:migrate && next build`,
  so the schema can't lag the code that depends on it. A bad migration fails the deploy instead of
  shipping a broken route.
- **Preview builds deliberately do not migrate.** Previews read the *production* database, so
  letting them migrate would let any pushed branch alter the production schema before review. A
  preview of a schema-changing branch will 500 on the new route until it merges. That's expected.

</details>

<details>
<summary><b>Roadmap</b></summary>

<br>

| Phase | | Status |
|---|---|---|
| **0** | Data foundation — sync elgoose → Postgres, verified | done |
| **1** | Shows & discovery — setlists, search, On This Day, upcoming | done |
| **2** | Songs & stats — per-song pages, song index, `/stats` cuts | done |
| **3** | Jam & set-flow analytics — segue lines, jam density by night and venue, the shelf | Oracle ships the first cut; era-aware analysis still open |
| 4 | Fan tracking — shows I've seen, personal stats, song life-list | planned |

The current design record (3.0, Yeti) is in [`docs/design/`](docs/design/). Earlier specs, plans,
reviews and handoffs are kept unedited in [`docs/archive/`](docs/archive/).

</details>

---

## Data source and attribution

> **Non-commercial fan project, not affiliated with Goose.**

Live-performance data comes from the community database at [elgoose.net](https://elgoose.net)
(the keyless [v2 API](https://elgoose.net/api/docs.php)), is cached locally, and is credited on
every page. Show notes under "From the coach's desk" are the band's own liner notes, and the
cover art on 3.0's show squares is the band's release art; both come from their official
[Bandcamp](https://goosetheband.bandcamp.com) releases (see
[`scripts/README-bandcamp.md`](scripts/README-bandcamp.md)). Listen and watch links resolve
against nugs.net's catalog, imported nightly.

Inspired in spirit by [dmbalmanac.com](https://dmbalmanac.com). Full data landscape:
[`docs/research/2026-06-26-data-landscape.md`](docs/research/2026-06-26-data-landscape.md).

## License

The **code** is [MIT](LICENSE).

The **data** is not mine to license. Setlists, shows, venues and songs belong to the elgoose
community; the coach's notes and the cover art belong to the band. MIT covers what's in this repository and
nothing more — see [`NOTICE`](NOTICE).

Made by [Tim VanBenschoten](https://timvanbenschoten.com).
