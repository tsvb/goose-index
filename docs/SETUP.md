# Setup

## Prerequisites
- **Node 24**
- **Postgres 16**, local. Which way depends on the machine:
  - **Docker** (the Windows machine, or anywhere it's installed): `npm run db:up` starts
    the `docker-compose.yml` database, and `npm run db:down` stops it.
  - **Homebrew** (the Mac, which has no Docker): `brew services run postgresql@16`.
  - **A Claude Code cloud session**: Postgres is installed but stopped. Run
    `service postgresql start`. The setup script has already migrated and synced once.

## First run
1. `cp .env.example .env` and adjust if needed (defaults match `docker-compose.yml`).
2. `npm install`
3. Start Postgres (see above).
4. `npm run db:migrate`   — create the tables
5. `npm run sync`         — pull Goose data from elgoose.net into Postgres
6. `npm run verify`       — confirm the data is correct
7. `npm run dev`          — start the app at http://localhost:3000

`sync` finishes by reporting what it wrote, and `verify` ends with `VERIFY OK`. The counts
climb as Goose plays more shows, so treat any number quoted in docs as a snapshot, not a
target. `verify` is what tells you the data is sound.

**Check the target before any write.** `.env` moves between localhost and the production
database. `db:migrate`, `sync`, `audit-source`, `bandcamp-known-ids` and every `import-*`
script print their target host before they touch anything; trust that line. `npm run dev`
and `npm run backfill-slugs` (which writes) print nothing, so read `.env` yourself before
pointing either anywhere.

## Useful commands
- `npm test` — offline test suite (fixtures + in-memory PGlite; no network/DB needed)
- `npm run typecheck` — TypeScript strict check
- `npm run build` — `next build`, needs no database (CI runs all three)
- `npm run audit-source` — read-only check of the database against elgoose (a show
  refiled onto another tour, a date moved, a show withdrawn)
- `npm run import-nugs` — load nugs.net's catalog, which backs the listen/watch links
- `npm run import-jam-maps -- <file.jsonl>` — load measured jam maps
  ([`docs/ear/CONTRACT.md`](ear/CONTRACT.md)); `--dry-run` checks the file and writes nothing
- `npm run backfill-slugs` — fill in any missing song slugs
- `npm run capture-fixtures` — refresh test fixtures from the live API

The nightly `sync.yml` Action runs migrate, sync, verify, audit-source and import-nugs, in
that order.

## Bandcamp: discography, covers, coach's notes (optional)

elgoose knows nothing about releases, so the band's Bandcamp is the only source for:

- the discography (`albums`, `album_tracks`), behind `/songs?sort=album`;
- each released night's link and cover art (`shows.bandcamp_url`, `shows.bandcamp_art_id`),
  shown on 3.0's show squares;
- the liner notes (`shows.coach_notes`), shown as "From the coach's desk" on `/stats/oracle`.

The site works fine without any of it: those sections render empty, and show squares fall
back to a date tile. It's a scrape and then two imports:

```bash
npm run scrape-bandcamp                              # ~10 min, resumable, caches to data/
npm run import-albums -- data/albums.jsonl           # discography
npm run import-bandcamp -- data/albums.jsonl --dry-run
npm run import-bandcamp -- data/albums.jsonl         # links, covers, coach's notes
```

For an incremental run, which is what the monthly `bandcamp.yml` Action does, write the
already-imported ids first and have the scraper skip them:

```bash
npm run bandcamp-known-ids -- data/known-album-ids.txt
npm run scrape-bandcamp -- --skip-ids-file data/known-album-ids.txt
```

On macOS the scraper needs a certificate bundle:
`SSL_CERT_FILE=$(python3 -c 'import certifi;print(certifi.where())') npm run scrape-bandcamp`.

See [`scripts/README-bandcamp.md`](../scripts/README-bandcamp.md).

## Notes on the data source
- The spine is the keyless [elgoose.net v2 API](https://elgoose.net/api/docs.php).
- The bare list endpoints cap at **4000 rows**, so the sync requests a high `limit`
  to pull the full history. Some songs (legacy ids like "Foxy Lady") are referenced by
  setlists but absent from `songs.json`; the sync backfills these from the setlist rows.
- Requests send a descriptive `User-Agent` (configurable via `ELGOOSE_USER_AGENT`) —
  the API returns HTTP 403 to requests without one.

## Data attribution
Live-performance data is sourced from the community database at
[elgoose.net](https://elgoose.net). This is a non-commercial fan project; data is cached
locally and elgoose is credited prominently. See
[`docs/research/2026-06-26-data-landscape.md`](research/2026-06-26-data-landscape.md).
