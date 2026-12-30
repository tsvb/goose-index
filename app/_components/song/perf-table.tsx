import Link from "@/app/_components/link";
import { showHref, RETURN_LABEL } from "@/lib/queries/format";
import type { SongPerf } from "@/lib/queries/songs";
import { JamStartMark, type JamStarts } from "../jam-map/song-marks";
import { ScrollTable } from "./scroll-table";

export function PerformanceTable({ perfs, starts }: { perfs: SongPerf[]; starts?: JamStarts }) {
  return (
    <ScrollTable swipeHint="Date pinned · swipe → for set, gap, time">
      <table className="song-table">
        <thead>
          <tr><th className="song-pin">Date</th><th>Venue</th><th>Set</th><th className="num">Gap</th><th className="num">Time</th><th>Notes</th></tr>
        </thead>
        <tbody>
          {perfs.map((p) => (
            <tr key={p.uniqueId}>
              <td className="song-pin"><Link href={showHref(p.date, p.order)}>{p.date}</Link></td>
              {/* Venue and city share a cell — one column fewer, so the
                  where survives on a phone without scrolling. */}
              <td>
                <span className="song-venue-name">{p.venue ?? "—"}</span>
                {p.city && <span className="song-venue-city">{p.city}</span>}
                {/* Here, not in Notes beside the star: a measurement isn't a
                    pick, and it adds no width to a table that already scrolls. */}
                {starts?.has(p.uniqueId) && <JamStartMark start={starts.get(p.uniqueId)!} />}
              </td>
              <td>{p.setLabel}</td>
              <td className="num gapcell">{p.gap ?? "—"}</td>
              <td className="num">{p.trackTime ?? "—"}</td>
              <td>
                {p.isDustedOff && <span className="song-bust" title={`First play in ${p.gap ?? 0} shows`}>{RETURN_LABEL} · {p.gap ?? 0}</span>}
                {p.isJamchart && <span className="song-jam">★ JAM</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollTable>
  );
}
