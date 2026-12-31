import { describe, expect, it } from "vitest";
import { config } from "./proxy";

// The proxy prefixes a page's path with its edition. An API route caught by
// the matcher would be rewritten to a page that doesn't exist.
describe("proxy matcher", () => {
  const matches = (path: string) => config.matcher.some((m) => new RegExp(`^${m}$`).test(path));

  it("leaves API routes alone", () => {
    expect(matches("/api/jam-maps/2026-04-22")).toBe(false);
    expect(matches("/api/live")).toBe(false);
  });

  it("still takes the pages", () => {
    expect(matches("/shows/2026-04-22")).toBe(true);
    expect(matches("/songs/arcadia")).toBe(true);
  });
});
