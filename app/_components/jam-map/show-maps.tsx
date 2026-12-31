import type { ReactNode } from "react";
import type { Experience } from "@/lib/experience";
import type { SetlistEntry } from "@/lib/queries/shows";
import { CONFIDENCE_FLOOR, clock, confidenceText, recordingCredit, type JamMapView, type PlacedJam } from "@/lib/jam-maps/display";
import { setLabel } from "../setlist/shared";
import { DocSection } from "../doc";
import { clsx } from "../clsx";
import { JamRidge } from "./ridge";

type Mapped = { entry: SetlistEntry; map: JamMapView };

/** "Jam starts at 6:12, likely between 6:04 and 6:21. Peak at 18:24. …" */
function reading(jam: PlacedJam): string {
  return [
    `Jam starts at ${clock(jam.startSec)}, likely between ${clock(jam.low)} and ${clock(jam.high)}.`,
    jam.peakSec != null ? `Peak at ${clock(jam.peakSec)}.` : null,
    jam.returnSec != null ? `The written part returns at ${clock(jam.returnSec)}.` : null,
  ].filter(Boolean).join(" ");
}

function unplaced(map: JamMapView): string {
  return map.withheldConfidence == null
    ? "No jam start found."
    : `Start not placed: confidence ${confidenceText(map.withheldConfidence)}, under the ${CONFIDENCE_FLOOR} needed to show one.`;
}

/** What stands behind the reading: versions, confidence, and the recording. */
function Evidence({ map, linkClass }: { map: JamMapView; linkClass?: string }) {
  return (
    <>
      {map.versionsCompared} versions compared
      {map.jam ? `, confidence ${confidenceText(map.jam.confidence)} of 1` : ""}. Measured on{" "}
      <a href={map.recordingUrl} className={linkClass}>{recordingCredit(map.source)}</a>.
    </>
  );
}

const MEASURED =
  "Measured by software that compares recordings of the same song. These are not jam-chart picks, and they can be wrong.";
const TIMES = "Times count from the song's first note on the recording named, so another recording can differ.";

/**
 * The show's measured jam maps, under the setlist. Draws nothing at all when
 * there is nothing to draw, so a show without maps is the page it always was.
 * 1.0 is a plain document with no charts: there each map is a line of text.
 */
export function ShowJamMaps({ maps, entries, experience }: { maps: JamMapView[]; entries: SetlistEntry[]; experience: Experience }) {
  const byId = new Map(maps.map((m) => [m.uniqueId, m]));
  const mapped: Mapped[] = entries.flatMap((entry) => {
    const map = byId.get(entry.uniqueId);
    return map ? [{ entry, map }] : [];
  });
  if (mapped.length === 0) return null;
  const placed = mapped.filter((m) => m.map.jam);
  const rest = mapped.filter((m) => !m.map.jam);

  if (experience === "minimal") return <PlainMaps placed={placed} rest={rest} />;

  const functional = experience === "functional";
  // One time scale for the whole section: a drawing is as wide as its song is long.
  const longest = Math.max(...mapped.map((m) => m.map.durationSec));
  const list = (items: Mapped[]) => (
    <ol className="space-y-6">
      {items.map((m) => <MapItem key={m.entry.uniqueId} {...m} longest={longest} />)}
    </ol>
  );
  return (
    <section className={clsx("jam-maps", functional ? "w2-panel mt-6" : "mt-12")}>
      {functional ? (
        <h2 className="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-[#1f5e93]">Jam maps</h2>
      ) : (
        <h2 className="mb-2 border-b border-line pb-2 text-[1.2rem] font-black text-ink">Jam maps</h2>
      )}
      <p className="mb-5 text-[0.78rem] leading-relaxed text-muted">
        {MEASURED} Each drawing is as wide as the song is long. Height is energy, scaled within its own recording, so
        heights don&apos;t compare between songs.
        {placed.length > 0 && (
          <>
            {" "}The solid part is the jam. The tall line is where it starts, and the band around it is the likely range.
            {placed.some((m) => m.map.jam?.peakSec != null) && " The dot is the peak."}
            {placed.some((m) => m.map.changes.length > 0) && " Ticks underneath mark a change in tempo, harmony or texture."}
          </>
        )}{" "}
        {TIMES}
      </p>
      {placed.length > 0 && list(placed)}
      {rest.length > 0 && (placed.length === 0 ? list(rest) : (
        <details className="mt-6 border-t border-line pt-3">
          <summary className="cursor-pointer text-[0.8rem] font-semibold text-ink">
            {rest.length} more {rest.length === 1 ? "song" : "songs"} mapped with no jam start shown
          </summary>
          <div className="mt-4">{list(rest)}</div>
        </details>
      ))}
    </section>
  );
}

function MapItem({ entry, map, longest }: Mapped & { longest: number }) {
  return (
    <li>
      <p className="flex items-baseline justify-between gap-3 text-[0.92rem]">
        <span className="min-w-0">
          <b className="font-bold text-ink">{entry.song}</b>
          <span className="ml-2 text-[0.75rem] text-faint">{setLabel(entry.setType, entry.setNumber)}</span>
        </span>
        <span className="shrink-0 font-mono text-[0.72rem] text-muted">{clock(map.durationSec)}</span>
      </p>
      <div className="mt-1.5" style={{ width: `${((map.durationSec / longest) * 100).toFixed(2)}%` }}>
        <JamRidge map={map} className="block h-[58px] w-full overflow-visible" />
      </div>
      <p className="mt-1.5 text-[0.82rem] leading-relaxed text-ink">{map.jam ? reading(map.jam) : unplaced(map)}</p>
      <p className="text-[0.75rem] leading-relaxed text-muted"><Evidence map={map} linkClass="link" /></p>
    </li>
  );
}

function PlainMaps({ placed, rest }: { placed: Mapped[]; rest: Mapped[] }) {
  const line = ({ entry, map }: Mapped): ReactNode => (
    <p key={entry.uniqueId} className="mb-3 text-sm">
      <b>{entry.song}</b> ({clock(map.durationSec)}). {map.jam ? reading(map.jam) : unplaced(map)}{" "}
      <span className="text-muted"><Evidence map={map} /></span>
    </p>
  );
  return (
    <DocSection title="Measured jam starts">
      <p className="mb-3 text-sm text-muted">{MEASURED} {TIMES}</p>
      {placed.map(line)}
      {rest.map(line)}
    </DocSection>
  );
}
