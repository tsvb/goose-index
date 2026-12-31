import { pgTable, integer, smallint, doublePrecision, text, boolean, date, index, jsonb, timestamp, primaryKey } from "drizzle-orm/pg-core";
import type { PgDatabase } from "drizzle-orm/pg-core";

export const artists = pgTable("artists", {
  artistId: integer("artist_id").primaryKey(),
  name: text("name").notNull(),
});

export const venues = pgTable("venues", {
  venueId: integer("venue_id").primaryKey(),
  name: text("name").notNull(),
  slug: text("slug"),
  city: text("city"),
  state: text("state"),
  country: text("country"),
  zip: text("zip"),
  capacity: integer("capacity"),
});

export const tours = pgTable("tours", {
  tourId: integer("tour_id").primaryKey(),
  name: text("name").notNull(),
  year: integer("year"),
});

export const songs = pgTable("songs", {
  songId: integer("song_id").primaryKey(),
  name: text("name").notNull(),
  slug: text("slug"),
  isOriginal: boolean("is_original").notNull().default(false),
  originalArtist: text("original_artist"),
});

export const shows = pgTable("shows", {
  showId: integer("show_id").primaryKey(),
  showDate: date("show_date").notNull(),
  artistId: integer("artist_id").notNull().references(() => artists.artistId),
  venueId: integer("venue_id").references(() => venues.venueId),
  tourId: integer("tour_id").references(() => tours.tourId),
  title: text("title"),
  permalink: text("permalink"),
  showOrder: integer("show_order"),
  notes: text("notes"),
  bandcampAlbumId: text("bandcamp_album_id"),
  bandcampUrl: text("bandcamp_url"),
  // The release's cover, as Bandcamp's art id (digits; the image URL is built
  // from it at render time — see bandcampArtUrl). Text, like the album id: art
  // ids outgrow a 32-bit integer.
  bandcampArtId: text("bandcamp_art_id"),
  nugsContainerId: integer("nugs_container_id"),
  nugsHasVideo: boolean("nugs_has_video"),
  coachNotes: text("coach_notes"),
  createdAt: text("created_at"),
  updatedAt: text("updated_at"),
}, (t) => ({
  dateIdx: index("shows_date_idx").on(t.showDate),
  venueIdx: index("shows_venue_idx").on(t.venueId),
  tourIdx: index("shows_tour_idx").on(t.tourId),
}));

export const performances = pgTable("performances", {
  uniqueId: text("unique_id").primaryKey(),
  showId: integer("show_id").notNull().references(() => shows.showId),
  songId: integer("song_id").notNull().references(() => songs.songId),
  setType: text("set_type"),
  setNumber: text("set_number"),
  position: integer("position"),
  trackTime: text("track_time"),
  transition: text("transition"),
  transitionId: integer("transition_id"),
  isJamchart: boolean("is_jamchart").notNull().default(false),
  jamchartNotes: text("jamchart_notes"),
  isReprise: boolean("is_reprise").notNull().default(false),
  // Mirrored from elgoose and read by nothing. It is 0 on all 9,595 setlist
  // rows the API serves, for every artist — so "this was a jam" means
  // `is_jamchart` alone, everywhere on the site. Kept because this table is a
  // faithful cache of the source, not a curated subset; `checkDeadJamFlag` in
  // lib/verify/checks.ts fails the nightly run if the field ever fills in.
  isJam: boolean("is_jam").notNull().default(false),
  isVerified: boolean("is_verified").notNull().default(false),
  footnote: text("footnote"),
}, (t) => ({
  showIdx: index("perf_show_idx").on(t.showId),
  songIdx: index("perf_song_idx").on(t.songId),
}));

// The discography, from the band's Bandcamp. elgoose is a setlist database and
// knows nothing about releases, so "which album is this song on?" can only be
// answered from here.
//
// `kind` separates the two things Bandcamp lumps together: 'studio' is the
// discography proper (LPs, EPs, singles, Ted Tapes, Chateau Sessions) and 'live'
// is an official live album (Live at MSG, Radio City…). The ~460 dated
// show-tape releases aren't albums at all and aren't imported. Live albums are
// stored but not used by the album sort — a song being on a live tape doesn't
// answer "which album is it on", and including them would put nearly every song
// on an "album".
export const albums = pgTable("albums", {
  albumId: text("album_id").primaryKey(), // bandcamp's id
  title: text("title").notNull(),
  slug: text("slug"),
  releaseDate: date("release_date"),
  numTracks: integer("num_tracks").notNull().default(0),
  url: text("url"),
  kind: text("kind").notNull().default("studio"),
});

// A track is a position on a release. `song_id` is null when the track can't be
// matched to a song in the catalog — an interlude, an intro, a title elgoose
// spells differently — and a null is kept rather than dropped so the tracklist
// stays a faithful record of the release.
export const albumTracks = pgTable("album_tracks", {
  albumId: text("album_id").notNull().references(() => albums.albumId),
  trackNum: integer("track_num").notNull(),
  title: text("title").notNull(),
  songId: integer("song_id").references(() => songs.songId),
  durationSec: integer("duration_sec"),
}, (t) => ({
  pk: primaryKey({ columns: [t.albumId, t.trackNum] }),
  songIdx: index("album_tracks_song_idx").on(t.songId),
}));

// Single-row coordination state for the live-show incremental sync: the
// atomic 60s claim on last_run_at is what stops concurrent page renders
// from stampeding elgoose during a show.
export const liveSyncState = pgTable("live_sync_state", {
  id: integer("id").primaryKey(),
  lastRunAt: timestamp("last_run_at", { withTimezone: true }),
  lastDate: text("last_date"),
  lastSummary: text("last_summary"),
});

/** What nugs's catalog API said, kept raw. The resolved winner lives on `shows`;
 *  this table is what lets `verify` tell "nugs doesn't have this night" apart from
 *  "we failed to match it". `fetched_at` makes staleness visible. */
export const nugsContainers = pgTable("nugs_containers", {
  containerId: integer("container_id").primaryKey(),
  performanceDate: date("performance_date").notNull(),
  venueName: text("venue_name"),
  venueCity: text("venue_city"),
  venueState: text("venue_state"),
  hasVideo: boolean("has_video").notNull().default(false),
  fetchedAt: timestamp("fetched_at", { withTimezone: true }),
}, (t) => ({
  dateIdx: index("nugs_containers_date_idx").on(t.performanceDate),
}));

/** A place inside a jam where the music changes character. */
export type JamMapChange = { sec: number; kind: "tempo" | "harmony" | "texture"; strength: number };

/** One recording's measured map of one performance (docs/ear/CONTRACT.md).
 *  A measurement, never a curator's pick: nothing here sets or reads
 *  `performances.is_jamchart`. All times are seconds from the song's first
 *  second of music on that recording. The jam_* columns are null when the
 *  engine found no jam; a jam it was unsure of keeps its numbers here and is
 *  withheld by the queries (lib/queries/jam-maps.ts).
 *
 *  The key cascades on delete because the nightly sync deletes performances
 *  elgoose has withdrawn, and a map must never be what makes that sync fail.
 *
 *  RLS on with no policy, like every public table (docs/DEPLOY.md). */
export const jamMaps = pgTable("jam_maps", {
  uniqueId: text("unique_id").notNull().references(() => performances.uniqueId, { onDelete: "cascade" }),
  recordingId: text("recording_id").notNull(),
  source: text("source").notNull(),
  recordingUrl: text("recording_url").notNull(),
  engine: text("engine").notNull(),
  durationSec: doublePrecision("duration_sec").notNull(),
  songOffsetSec: doublePrecision("song_offset_sec").notNull(),
  energy: smallint("energy").array().notNull(),
  jamStartSec: doublePrecision("jam_start_sec"),
  jamStartLow: doublePrecision("jam_start_low"),
  jamStartHigh: doublePrecision("jam_start_high"),
  jamConfidence: doublePrecision("jam_confidence"),
  returnSec: doublePrecision("return_sec"),
  peakSec: doublePrecision("peak_sec"),
  changes: jsonb("changes").$type<JamMapChange[]>().notNull(),
  versionsCompared: integer("versions_compared").notNull(),
  score: doublePrecision("score"),
  importedAt: timestamp("imported_at", { withTimezone: true }).notNull().defaultNow(),
}, (t) => ({
  pk: primaryKey({ columns: [t.uniqueId, t.recordingId] }),
})).enableRLS();

export type AppDb = PgDatabase<any, Record<string, never>, any>;
