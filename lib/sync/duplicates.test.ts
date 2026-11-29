import { describe, it, expect } from "vitest";
import { splitSourceDuplicates } from "./duplicates";
import type { ShowRow } from "../elgoose/types";

const TODAY = "2026-11-29";
const row = (showId: number, over: Partial<ShowRow> = {}): ShowRow => ({
  showId, showDate: "2016-10-29", artistId: 1, venueId: 45, tourId: 1, title: null,
  permalink: null, showOrder: 1, notes: null, createdAt: null, updatedAt: null, ...over,
});
const dropped = (shows: ShowRow[], logged: number[] = []) =>
  splitSourceDuplicates(shows, new Set(logged), TODAY).duplicates.map((s) => s.showId);

describe("splitSourceDuplicates", () => {
  it("drops the empty twin of a show that has a setlist", () => {
    expect(dropped([row(1), row(2)], [2])).toEqual([1]);
  });

  it("keeps the lowest show_id when neither twin has a setlist", () => {
    expect(dropped([row(2), row(1)])).toEqual([2]);
  });

  it("never drops a row that has a setlist, even when its twin has one too", () => {
    expect(dropped([row(1), row(2)], [1, 2])).toEqual([]);
  });

  it("leaves two shows that differ in venue, show number or date", () => {
    expect(dropped([row(1), row(2, { venueId: 9 })], [1])).toEqual([]);
    expect(dropped([row(1), row(2, { showOrder: 2 })], [1])).toEqual([]);
    expect(dropped([row(1), row(2, { showDate: "2016-10-30" })], [1])).toEqual([]);
  });

  it("leaves an upcoming or same-day pair alone — no setlist yet is not a duplicate", () => {
    expect(dropped([row(1, { showDate: "2027-04-09" }), row(2, { showDate: "2027-04-09" })])).toEqual([]);
    expect(dropped([row(1, { showDate: TODAY }), row(2, { showDate: TODAY })])).toEqual([]);
  });

  it("leaves a row that carries a title, or has no venue to compare", () => {
    expect(dropped([row(1), row(2, { title: "Late Show" })], [1])).toEqual([]);
    expect(dropped([row(1, { venueId: null }), row(2, { venueId: null })])).toEqual([]);
  });

  it("returns every row in exactly one of the two lists", () => {
    const { held, duplicates } = splitSourceDuplicates([row(1), row(2), row(3, { venueId: 9 })], new Set([2]), TODAY);
    expect(held.map((s) => s.showId)).toEqual([2, 3]);
    expect(duplicates.map((s) => s.showId)).toEqual([1]);
  });
});
