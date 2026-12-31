import { clock, type JamMapView } from "@/lib/jam-maps/display";

/**
 * One recording's energy, drawn as a ridge along the song's length.
 *
 * It has to read as a measurement and never as the jam-chart star, so it wears
 * no heat: the ridge is the record's structure (steel), quiet where the band
 * plays the song as written and full where it doesn't. The one hand-colored
 * mark is the reading itself, where the jam starts, with its likely range as
 * the band around it. Nothing here is ember.
 *
 * x is seconds and y is energy 0-100, stretched to the element. Marks use
 * non-scaling strokes so the stretch can't bend them; the peak is a
 * zero-length round-capped stroke, which is a dot at any stretch.
 */

/** The ridge sits between TOP (energy 100) and BASE (energy 0). */
const TOP = 8;
const BASE = 50;
const HEIGHT = 58;
/** At most this many steps across a song: finer is hair no screen can show. */
const MAX_STEPS = 180;

const f = (n: number) => String(Number(n.toFixed(1)));

export type Step = { sec: number; energy: number };

/** Per-second energy averaged into even steps, each placed at its own middle. */
export function steps(energy: number[], durationSec: number): Step[] {
  const size = Math.max(1, Math.ceil(energy.length / MAX_STEPS));
  const out: Step[] = [];
  for (let i = 0; i < energy.length; i += size) {
    const part = energy.slice(i, i + size);
    out.push({
      sec: Math.min(i + part.length / 2, durationSec),
      energy: part.reduce((a, b) => a + b, 0) / part.length,
    });
  }
  return out;
}

function energyAt(s: Step[], sec: number): number {
  if (sec <= s[0].sec) return s[0].energy;
  for (let i = 1; i < s.length; i++) {
    if (sec > s[i].sec) continue;
    const a = s[i - 1];
    const b = s[i];
    return a.energy + ((b.energy - a.energy) * (sec - a.sec)) / (b.sec - a.sec || 1);
  }
  return s[s.length - 1].energy;
}

const y = (energy: number) => BASE - (energy / 100) * (BASE - TOP);

/** The ridge between two places, closed down to the baseline. */
function area(s: Step[], from: number, to: number): string {
  const at = (sec: number) => `${f(sec)} ${f(y(energyAt(s, sec)))}`;
  const inner = s.filter((p) => p.sec > from && p.sec < to).map((p) => `${f(p.sec)} ${f(y(p.energy))}`);
  return `M${f(from)} ${BASE} L${[at(from), ...inner, at(to)].join(" L")} L${f(to)} ${BASE} Z`;
}

export function JamRidge({ map, className }: { map: JamMapView; className?: string }) {
  if (map.energy.length === 0) return null;
  const D = map.durationSec;
  const s = steps(map.energy, D);
  const { jam } = map;
  const end = jam?.returnSec ?? D;
  const quiet = jam ? [[0, jam.startSec], ...(end < D ? [[end, D]] : [])] : [[0, D]];
  return (
    <svg
      viewBox={`0 0 ${f(D)} ${HEIGHT}`}
      preserveAspectRatio="none"
      className={className}
      role="img"
      aria-label={jam ? `Energy over ${clock(D)}, jam starting at ${clock(jam.startSec)}` : `Energy over ${clock(D)}`}
    >
      {quiet.filter(([a, b]) => b > a).map(([a, b]) => (
        <path key={a} data-part={jam ? "written" : "unplaced"} d={area(s, a, b)} fill="var(--steel)" fillOpacity={0.34} />
      ))}
      {jam && <path data-part="jam" d={area(s, jam.startSec, end)} fill="var(--steel)" fillOpacity={0.9} />}
      <line x1={0} y1={BASE} x2={f(D)} y2={BASE} stroke="var(--steel)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
      {jam && (
        <>
          {map.changes.map((c, i) => (
            <line
              key={i}
              data-mark="change"
              x1={f(c.sec)}
              y1={BASE + 2}
              x2={f(c.sec)}
              y2={HEIGHT}
              stroke="var(--faint)"
              strokeWidth={1.5}
              vectorEffect="non-scaling-stroke"
            />
          ))}
          <rect data-mark="range" x={f(jam.low)} y={0} width={f(jam.high - jam.low)} height={BASE} fill="var(--hand)" fillOpacity={0.3} />
          <line
            data-mark="start"
            x1={f(jam.startSec)}
            y1={0}
            x2={f(jam.startSec)}
            y2={BASE}
            stroke="var(--hand)"
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
          />
          {jam.peakSec != null && (
            <line
              data-mark="peak"
              x1={f(jam.peakSec)}
              y1={f(y(energyAt(s, jam.peakSec)))}
              x2={f(jam.peakSec)}
              y2={f(y(energyAt(s, jam.peakSec)))}
              stroke="var(--ink)"
              strokeWidth={6}
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
            />
          )}
        </>
      )}
    </svg>
  );
}
