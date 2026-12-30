import { describe, expect, it } from "vitest";
import { validateJamMap } from "./validate";
import { jamMapLine } from "./fixture";

const known = new Set(["p1"]);
const reason = (raw: unknown) => {
  const v = validateJamMap(raw, known);
  return v.ok ? null : v.reason;
};
const jam = (over: Record<string, unknown>) => jamMapLine({ jam: { ...jamMapLine().jam, ...over }, changes: [] });

describe("validateJamMap", () => {
  it("flattens a map that keeps the contract, changing no number", () => {
    const v = validateJamMap(jamMapLine(), known);
    expect(v).toMatchObject({
      ok: true,
      map: {
        uniqueId: "p1", recordingId: "goose2026-04-22.a", source: "archive.org", durationSec: 99.5, songOffsetSec: 4.2,
        jamStartSec: 40, jamStartLow: 36, jamStartHigh: 47, jamConfidence: 0.81, returnSec: 90, peakSec: 70,
        versionsCompared: 41, score: 0.92,
      },
    });
  });

  it("takes a map with no jam, no return and no score", () => {
    expect(reason(jamMapLine({ jam: null, changes: [], score: null }))).toBeNull();
    expect(reason(jam({ returnSec: null }))).toBeNull();
  });

  it("keeps the numbers of a low-confidence jam: withholding is the site's job", () => {
    expect(validateJamMap(jam({ confidence: 0.2 }), known)).toMatchObject({ ok: true, map: { jamStartSec: 40, jamConfidence: 0.2 } });
  });

  it("refuses the wrong schema, an unknown source and an unknown performance", () => {
    expect(reason(jamMapLine({ schema: 2 }))).toMatch(/schema 2/);
    for (const source of ["nugs.net", "yeti", "youtube", "constructor"]) {
      expect(reason(jamMapLine({}, { source }))).toMatch(/unknown source/);
    }
    expect(reason(jamMapLine({ uniqueId: "nope" }))).toMatch(/unknown uniqueId: nope/);
  });

  it("refuses energy of the wrong length or scale", () => {
    expect(reason(jamMapLine({ energy: Array(99).fill(1) }))).toMatch(/99 values, expected 100/);
    expect(reason(jamMapLine({ energy: Array(100).fill(101) }))).toMatch(/0–100/);
    expect(reason(jamMapLine({ energy: Array(100).fill(1.5) }))).toMatch(/0–100/);
  });

  it("refuses times out of order", () => {
    expect(reason(jam({ low: 41 }))).toMatch(/out of order/);
    expect(reason(jam({ high: 39 }))).toMatch(/out of order/);
    expect(reason(jam({ returnSec: 40 }))).toMatch(/out of order/);
    expect(reason(jam({ peakSec: 39 }))).toMatch(/out of order/);
    expect(reason(jam({ peakSec: 95 }))).toMatch(/out of order/); // after the return
    expect(reason(jam({ high: 120 }))).toMatch(/outside/); // past the end
    expect(reason(jamMapLine({ changes: [{ sec: 60, kind: "tempo", strength: 1 }, { sec: 50, kind: "tempo", strength: 1 }] }))).toMatch(/changes/);
  });

  it("refuses changes outside the jam, of an unknown kind, or with no jam", () => {
    expect(reason(jamMapLine({ changes: [{ sec: 10, kind: "tempo", strength: 1 }] }))).toMatch(/outside/);
    expect(reason(jamMapLine({ changes: [{ sec: 50, kind: "mood", strength: 1 }] }))).toMatch(/unknown: mood/);
    expect(reason(jamMapLine({ jam: null }))).toMatch(/without a jam/);
  });

  it("refuses a link that isn't https on the source's own site: it is printed as an href", () => {
    for (const url of ["javascript:alert(1)", "http://archive.org/details/x", "https://archive.org.evil.com/x", "https://play.nugs.net/x", "nope"]) {
      expect(reason(jamMapLine({}, { url })), url).toMatch(/recording\.url/);
    }
    expect(reason(jamMapLine({}, { source: "bandcamp-purchase", url: "https://goosetheband.bandcamp.com/album/x" }))).toBeNull();
  });

  it("refuses a path on a private disk", () => {
    for (const file of ["/home/x/a.flac", "C:\\a.flac", "~/a.flac", "file:///a.flac"]) {
      expect(reason(jamMapLine({}, { file })), file).toMatch(/path on a disk/);
    }
  });

  it("refuses junk without throwing", () => {
    for (const raw of [null, 3, [], {}, { schema: 1 }]) expect(reason(raw)).not.toBeNull();
  });
});
