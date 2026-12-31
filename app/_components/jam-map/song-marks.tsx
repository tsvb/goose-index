import type { SongJamStart } from "@/lib/queries/jam-maps";
import { clock } from "@/lib/jam-maps/display";

/** The measured starts by performance. Undefined on a page with none, so the
 *  tables have one thing to check and render exactly as they did before. */
export type JamStarts = ReadonlyMap<string, SongJamStart>;

/** The starts that belong to these rows, or undefined when none do. */
export function startsFor(perfs: { uniqueId: string }[], starts: SongJamStart[]): JamStarts | undefined {
  const ids = new Set(perfs.map((p) => p.uniqueId));
  const own = starts.filter((s) => ids.has(s.uniqueId));
  return own.length > 0 ? new Map(own.map((s) => [s.uniqueId, s])) : undefined;
}

export const rangeText = (s: SongJamStart) => `${clock(s.jam.low)}–${clock(s.jam.high)}`;

const W = 48;

/** The compact map: the song as a line, the jam as its thick part, a tall
 *  stroke where it starts, and the likely range in figures. */
export function JamStartMark({ start }: { start: SongJamStart }) {
  const { jam, durationSec, versionsCompared } = start;
  const x = (sec: number) => ((sec / durationSec) * W).toFixed(1);
  return (
    <span
      className="jam-start flex items-center gap-1.5 whitespace-nowrap text-[0.72rem] tabular-nums text-muted"
      title={`Measured: jam starts at ${clock(jam.startSec)}, likely ${rangeText(start)}. ${versionsCompared} versions compared.`}
    >
      <svg width={W} height={12} viewBox={`0 0 ${W} 12`} aria-hidden="true" className="shrink-0">
        <line x1={0} y1={7} x2={W} y2={7} stroke="var(--steel)" strokeOpacity={0.45} strokeWidth={2} />
        <line data-part="jam" x1={x(jam.startSec)} y1={7} x2={x(jam.returnSec ?? durationSec)} y2={7} stroke="var(--steel)" strokeWidth={5} />
        <line data-mark="start" x1={x(jam.startSec)} y1={1} x2={x(jam.startSec)} y2={12} stroke="var(--hand)" strokeWidth={2} />
      </svg>
      jam starts {rangeText(start)}
    </span>
  );
}

/** The key under the table. It carries the evidence the small mark can't. */
export function JamStartKey({ starts, plain = false }: { starts: JamStarts; plain?: boolean }) {
  const n = starts.size;
  const versions = [...starts.values()].map((s) => s.versionsCompared);
  const lo = Math.min(...versions);
  const hi = Math.max(...versions);
  const evidence =
    `${n} ${n === 1 ? "performance" : "performances"} here ${n === 1 ? "has" : "have"} one, ` +
    `from ${lo === hi ? lo : `${lo} to ${hi}`} versions compared.`;
  return plain ? (
    <p className="doc-crumb">
      &quot;Jam starts&quot; is the likely range, measured by software from recordings, not jam-chart picks. {evidence} Each show page
      names the recording and the confidence.
    </p>
  ) : (
    <p className="mt-3 text-[0.75rem] leading-relaxed text-muted">
      The small line is a measured jam map: the song&apos;s length, thick where the jam runs, with a tall stroke at its
      start and the likely range in figures. Software measured it from recordings; it is not a jam-chart pick. {evidence}{" "}
      Each show page has the full drawing, the recording and the confidence.
    </p>
  );
}
