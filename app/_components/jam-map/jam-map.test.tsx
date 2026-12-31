import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { SetlistEntry } from "@/lib/queries/shows";
import type { SongJamStart } from "@/lib/queries/jam-maps";
import { clock, confidenceText, type JamMapView } from "@/lib/jam-maps/display";
import { ShowJamMaps } from "./show-maps";
import { JamRidge, steps } from "./ridge";
import { JamStartKey, JamStartMark, startsFor } from "./song-marks";

const jam = { startSec: 372, low: 364, high: 381, confidence: 0.81, returnSec: 1490, peakSec: 1104 };
const view = (over: Partial<JamMapView> = {}): JamMapView => ({
  uniqueId: "a", source: "archive.org", recordingUrl: "https://archive.org/details/x",
  durationSec: 1600, energy: Array.from({ length: 1600 }, (_, i) => (i === 1104 ? 100 : 40)),
  versionsCompared: 41, jam, withheldConfidence: null, changes: [{ sec: 640, kind: "harmony", strength: 0.7 }], ...over,
});
const withheld = (uniqueId: string) => view({ uniqueId, durationSec: 800, energy: Array(800).fill(40), jam: null, withheldConfidence: 0.31, changes: [] });
const entry = (uniqueId: string, song: string) => ({ uniqueId, song, setType: "Set", setNumber: "1", isJamchart: false }) as SetlistEntry;
const entries = [entry("a", "Yeti"), entry("b", "Arcadia")];
const show = (maps: JamMapView[], experience: "fancy" | "functional" | "minimal" = "fancy") =>
  renderToStaticMarkup(<ShowJamMaps maps={maps} entries={entries} experience={experience} />);

describe("JamRidge", () => {
  it("draws the written parts quieter than the jam, the start with its range, the peak and the changes", () => {
    const html = renderToStaticMarkup(<JamRidge map={view()} />);
    const opacity = (part: string) => [...html.matchAll(new RegExp(`data-part="${part}"[^>]*fill-opacity="([\\d.]+)"`, "g"))].map((m) => Number(m[1]));
    expect(opacity("written")).toHaveLength(2); // before the start, after the return
    expect(Math.max(...opacity("written"))).toBeLessThan(opacity("jam")[0]);
    expect(html).toMatch(/data-mark="range" x="364" y="0" width="17"/);
    expect(html).toMatch(/data-mark="start" x1="372"/);
    expect(html).toMatch(/data-mark="peak" x1="1104"/);
    expect(html.match(/data-mark="change"/g)).toHaveLength(1);
  });

  it("wears no heat: ember is the curator's jam, and hand marks only the reading", () => {
    const html = renderToStaticMarkup(<JamRidge map={view()} />);
    expect(html).not.toContain("ember");
    expect(html).not.toContain("foil");
    expect(html.match(/var\(--hand\)/g)).toHaveLength(2); // the start line and its band
  });

  it("draws the curve and nothing else when the start is withheld", () => {
    const html = renderToStaticMarkup(<JamRidge map={withheld("a")} />);
    expect(html).toContain('data-part="unplaced"');
    expect(html).not.toContain("data-mark");
    expect(html).not.toContain('data-part="jam"');
  });

  it("averages seconds into even steps without moving or losing any", () => {
    const s = steps([0, 10, 20, 30], 3.5);
    expect(s.map((p) => p.energy)).toEqual([0, 10, 20, 30]);
    expect(steps(Array(1600).fill(7), 1600).every((p) => p.energy === 7)).toBe(true);
    expect(steps(Array(1600).fill(7), 1600).length).toBeLessThanOrEqual(180);
  });
});

describe("ShowJamMaps", () => {
  it("renders nothing at all without maps, in every edition", () => {
    for (const e of ["fancy", "functional", "minimal"] as const) expect(show([], e)).toBe("");
    // A map whose performance isn't in this setlist is not this show's.
    expect(show([view({ uniqueId: "elsewhere" })])).toBe("");
  });

  it("states the start with its range, the versions, the confidence and the recording", () => {
    for (const e of ["fancy", "functional", "minimal"] as const) {
      const html = show([view()], e);
      expect(html).toContain("Jam starts at 6:12, likely between 6:04 and 6:21.");
      expect(html).toContain("Peak at 18:24.");
      expect(html).toContain("41 versions compared, confidence 0.81 of 1");
      expect(html).toContain('href="https://archive.org/details/x"');
      expect(html).toContain("not jam-chart picks");
    }
  });

  it("never wears the curator's mark or puts hand on text", () => {
    for (const e of ["fancy", "functional"] as const) {
      const html = show([view()], e);
      expect(html).not.toMatch(/★|text-ember|text-hand|w2-star|--ember/);
    }
  });

  it("says a start was not placed, and gives no time for it", () => {
    const html = show([withheld("a")]);
    expect(html).toContain("Start not placed: confidence 0.31, under the 0.5 needed to show one.");
    expect(html).not.toContain("Jam starts at");
    expect(html).not.toContain("The tall line");
  });

  it("says no jam was found when none was", () => {
    expect(show([view({ jam: null, changes: [] })])).toContain("No jam start found.");
  });

  it("folds the songs without a start under the ones with one, on one time scale", () => {
    const html = show([view(), withheld("b")]);
    expect(html).toContain("1 more song mapped with no jam start shown");
    expect(html).toContain("width:100.00%");
    expect(html).toContain("width:50.00%"); // 800s beside 1600s
  });

  it("1.0 is a line of text, no chart", () => {
    const html = show([view(), withheld("b")], "minimal");
    expect(html).not.toContain("<svg");
    expect(html).toContain("Measured jam starts");
  });
});

describe("song page marks", () => {
  const start = (uniqueId: string, versionsCompared = 41): SongJamStart => ({ uniqueId, durationSec: 1600, versionsCompared, jam });

  it("has nothing to hand the tables when no row in view has a start", () => {
    expect(startsFor([{ uniqueId: "z" }], [start("a")])).toBeUndefined();
    expect(startsFor([{ uniqueId: "a" }], [start("a"), start("b")])?.size).toBe(1);
  });

  it("prints the range, not a bare second", () => {
    const html = renderToStaticMarkup(<JamStartMark start={start("a")} />);
    expect(html).toContain("6:04–6:21");
    expect(html).toContain("41 versions compared");
    expect(html).not.toMatch(/ember|★/);
  });

  it("the key counts its evidence at render", () => {
    const html = renderToStaticMarkup(<JamStartKey starts={new Map([["a", start("a", 12)], ["b", start("b", 41)]])} />);
    expect(html).toContain("2 performances here have one, from 12 to 41 versions compared.");
  });
});

describe("display helpers", () => {
  it("clock never rounds to hours, or to :60", () => {
    expect(clock(372)).toBe("6:12");
    expect(clock(59.7)).toBe("1:00");
    expect(clock(4334)).toBe("72:14");
  });
  it("a confidence under the floor never prints as the floor", () => {
    expect(confidenceText(0.499)).toBe("0.49");
    expect(confidenceText(0.81)).toBe("0.81");
    expect(confidenceText(0.29)).toBe("0.29");
  });
});
