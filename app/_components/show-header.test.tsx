import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ShowHeader } from "./show-header";
import type { ShowDetail, SetlistEntry } from "@/lib/queries/shows";

const show: ShowDetail = {
  showId: 1, date: "2026-06-26", order: null, sourceOrder: null, venue: "Red Hat Amphitheater",
  city: "Raleigh", state: "NC", country: "USA", tour: "Summer Tour 2026", tourId: 7,
  songCount: 2, hasNotes: false, venueId: 9, permalink: null, notes: null, bandcampUrl: null,
  nugsContainerId: null, nugsHasVideo: null,
};
const setlist = [
  { setType: "Set", setNumber: "1", trackTime: "9:00" },
  { setType: "Set", setNumber: "1", trackTime: "8:00" },
] as SetlistEntry[];

const nugsShow = { showId: 1, date: "2024-04-20", order: 1, venue: "The Salt Shed", city: "Chicago", state: "IL", country: "USA", tour: null, tourId: null, songCount: 2, hasNotes: false, venueId: 9, permalink: "p", notes: null } as ShowDetail;
const emptySetlist: SetlistEntry[] = [];

describe("ShowHeader", () => {
  it("minimal renders a breadcrumb, an h1, and a facts table — no hero glow", () => {
    const html = renderToStaticMarkup(<ShowHeader show={show} date="2026-06-26" setlist={setlist} experience="minimal" />);
    expect(html).toContain("<h1");
    expect(html).toContain("<table");
    expect(html).toContain("Red Hat Amphitheater");
    expect(html).not.toContain("stage-glow");
  });
  it("functional renders compact stat chips, no big hero", () => {
    const html = renderToStaticMarkup(<ShowHeader show={show} date="2026-06-26" setlist={setlist} experience="functional" />);
    expect(html).toContain("2026");
    expect(html).not.toContain("stage-glow");
  });
  it("functional renders the date as a real h1 (the page's only one)", () => {
    const html = renderToStaticMarkup(<ShowHeader show={show} date="2026-06-26" setlist={setlist} experience="functional" />);
    expect(html.match(/<h1/g)).toHaveLength(1);
    expect(html).toMatch(/<h1[^>]*>June 26, 2026<\/h1>/);
  });
  it("fancy renders a kicker (weekday folded, tour name kept authored-case) and one h1 with the long date — no stage glow, no almanac hook, no entry stamp", () => {
    const html = renderToStaticMarkup(<ShowHeader show={show} date="2026-06-26" setlist={setlist} experience="fancy" />);
    expect(html).not.toContain("stage-glow");
    expect(html).not.toContain("almanac-masthead");
    expect(html).not.toContain("entry-stamp");
    expect(html).toContain("friday"); // the weekday chrome token folds
    expect(html.match(/<h1[^>]*>/g)?.length).toBe(1);
    expect(html).toMatch(/<h1[^>]*>June 26, 2026<\/h1>/);
  });
  it("fancy keeps the authored tour name's case in the kicker — casing is a fact about the data, not chrome", () => {
    const html = renderToStaticMarkup(<ShowHeader show={show} date="2026-06-26" setlist={setlist} experience="fancy" />);
    expect(html).toContain(">Summer Tour 2026<"); // not "summer tour 2026"
    // The kicker <p> itself carries no blanket lowercase class anymore — only
    // the weekday token folds, done explicitly in JS (see above).
    expect(html).toContain('<p class="text-[0.9rem] text-muted">');
  });
  it("ignores a stray entryNumber — the prop moved to the page's folio", () => {
    // ShowHeader's type no longer declares entryNumber; cast past it to prove
    // the component itself carries no stamp-rendering path for it anymore.
    const props = { show, date: "2026-06-26", setlist, experience: "fancy" as const, entryNumber: 812 };
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const html = renderToStaticMarkup(<ShowHeader {...(props as any)} />);
    expect(html).not.toContain("entry-stamp");
    expect(html).not.toContain("No. 812");
  });
});

describe("ShowHeader nugs affordance", () => {
  const nugsSetlist = [
    { setType: "Set", setNumber: "1", trackTime: "9:00" },
    { setType: "Set", setNumber: "1", trackTime: "8:00" },
  ] as SetlistEntry[];
  for (const exp of ["fancy", "functional", "minimal"] as const) {
    it(`emits a show-level applenugs Listen link in ${exp} when a setlist exists`, () => {
      const html = renderToStaticMarkup(<ShowHeader show={nugsShow} date="2024-04-20" setlist={nugsSetlist} experience={exp} />);
      // renderToStaticMarkup HTML-encodes & in attributes; check both the scheme and the encoded venue
      expect(html).toContain("applenugs://show/2024-04-20?artist=Goose");
      expect(html).toContain("The%20Salt%20Shed");
      expect(html).toContain("media=video"); // the Watch variant
    });
  }
});

describe("ShowHeader with no setlist", () => {
  for (const exp of ["fancy", "functional", "minimal"] as const) {
    it(`hides the Listen/Watch links and the zero stats row in ${exp}`, () => {
      const html = renderToStaticMarkup(<ShowHeader show={nugsShow} date="2024-04-20" setlist={emptySetlist} experience={exp} />);
      expect(html).not.toContain("applenugs://");
      expect(html).not.toContain("0 songs");
    });
  }
  it("fancy keeps the elgoose source link visible", () => {
    const html = renderToStaticMarkup(<ShowHeader show={nugsShow} date="2024-04-20" setlist={emptySetlist} experience="fancy" />);
    expect(html).toContain("elgoose.net/setlists/p");
  });
});

// Only tonight's show may promise a setlist. A show to come hasn't been
// played; a past night nobody logged (166 of them as of 12/17/2026, back to
// 2017) says it has none on file, not that one is on its way.
describe("ShowHeader with no setlist, by where the show stands on the clock", () => {
  // 12/17/2026, noon ET.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-17T17:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  const says = {
    fancy: { tonight: "Setlist not yet in the ledger — check back soon", upcoming: "Not played yet", past: "No setlist in the ledger" },
    functional: { tonight: "Setlist not yet posted — check back soon.", upcoming: "Not played yet.", past: "No setlist on file." },
    minimal: { tonight: "Setlist not yet posted", upcoming: "Not played yet", past: "No setlist on file" },
  };
  const at = (date: string, experience: keyof typeof says) =>
    renderToStaticMarkup(<ShowHeader show={{ ...nugsShow, date }} date={date} setlist={emptySetlist} experience={experience} />);

  for (const exp of ["fancy", "functional", "minimal"] as const) {
    it(`${exp}: tonight's show keeps its "not yet"`, () => {
      expect(at("2026-12-17", exp)).toContain(says[exp].tonight);
    });
    it(`${exp}: a show to come says it hasn't been played, and promises nothing soon`, () => {
      const html = at("2027-01-20", exp);
      expect(html).toContain(says[exp].upcoming);
      expect(html).not.toContain("soon");
    });
    it(`${exp}: a past night nobody logged says so, with no "yet" or "soon"`, () => {
      const html = at("2017-12-16", exp);
      expect(html).toContain(says[exp].past);
      expect(html).not.toMatch(/\byet\b/i); // \b: the yeti- classes don't count
      expect(html).not.toContain("soon");
    });
  }
});

describe("ShowHeader nugs.net control", () => {
  const withContainer = { ...nugsShow, nugsContainerId: 46887, nugsHasVideo: true } as ShowDetail;
  const withoutContainer = { ...nugsShow, nugsContainerId: null, nugsHasVideo: null } as ShowDetail;

  for (const experience of ["minimal", "functional", "fancy"] as const) {
    it(`${experience}: links the exact release when a container is known`, () => {
      const html = renderToStaticMarkup(
        <ShowHeader show={withContainer} date="2024-04-20" setlist={setlist} experience={experience} />);
      expect(html).toContain("https://play.nugs.net/release/46887");
    });

    it(`${experience}: omits the control when no container is known`, () => {
      const html = renderToStaticMarkup(
        <ShowHeader show={withoutContainer} date="2024-04-20" setlist={setlist} experience={experience} />);
      expect(html).not.toContain("play.nugs.net/release/");
    });
  }

  it("the Watch button falls back to the video route, and Listen to the audio route", () => {
    const html = renderToStaticMarkup(
      <ShowHeader show={withContainer} date="2024-04-20" setlist={setlist} experience="fancy" />);
    // Tie each fallback to ITS anchor — a bare toContain would pass even if the
    // two fallbacks were swapped, since both URLs appear somewhere on the page.
    expect(html).toMatch(/<a[^>]*class="nugs-show watch"[^>]*data-fallback="https:\/\/play\.nugs\.net\/watch\/release\/46887"/);
    expect(html).toMatch(/<a[^>]*class="nugs-show nugs-primary"[^>]*data-fallback="https:\/\/play\.nugs\.net\/release\/46887"/);
  });

  it("without a container the fallbacks stay the artist+date search", () => {
    const html = renderToStaticMarkup(
      <ShowHeader show={withoutContainer} date="2024-04-20" setlist={setlist} experience="fancy" />);
    expect(html).toContain("play.nugs.net/#/search?searchTerm=Goose%202024-04-20");
  });

  // 283 of 485 containers are audio-only (measured 2026-08-18): sending an
  // app-less Watch click to /watch/release/<id> for those would land on a
  // container with no video. Watch's fallback is the exact video page only
  // when has_video is true; otherwise it degrades to the pre-branch search —
  // Listen's fallback is unaffected either way.
  it("the Watch fallback degrades to search when the container has no video", () => {
    const audioOnly = { ...nugsShow, nugsContainerId: 46887, nugsHasVideo: false } as ShowDetail;
    const html = renderToStaticMarkup(
      <ShowHeader show={audioOnly} date="2024-04-20" setlist={setlist} experience="fancy" />);
    expect(html).toMatch(/<a[^>]*class="nugs-show watch"[^>]*data-fallback="https:\/\/play\.nugs\.net\/#\/search\?searchTerm=Goose%202024-04-20"/);
    expect(html).toMatch(/<a[^>]*class="nugs-show nugs-primary"[^>]*data-fallback="https:\/\/play\.nugs\.net\/release\/46887"/);
  });

  it("the Watch fallback degrades to search when has_video is unknown (null)", () => {
    const unknownVideo = { ...nugsShow, nugsContainerId: 46887, nugsHasVideo: null } as ShowDetail;
    const html = renderToStaticMarkup(
      <ShowHeader show={unknownVideo} date="2024-04-20" setlist={setlist} experience="fancy" />);
    expect(html).toMatch(/<a[^>]*class="nugs-show watch"[^>]*data-fallback="https:\/\/play\.nugs\.net\/#\/search\?searchTerm=Goose%202024-04-20"/);
  });
});

describe("ShowHeader in 3.0 (Yeti)", () => {
  const base = {
    showId: 1, date: "2026-06-26", order: 1, venue: "Red Hat Amphitheater", venueId: 9, city: "Raleigh", state: "NC",
    country: "USA", tour: "Summer Tour 2026", tourId: 7, notes: null, permalink: null, bandcampUrl: null,
    nugsContainerId: null, nugsHasVideo: null,
  } as unknown as ShowDetail;
  it("prints the date on a flat tile (no bubble) when the setlist is logged", () => {
    const one = [{ uniqueId: "x", song: "Hot Tea", setNumber: "1", position: 1, trackTime: "8:00" }] as unknown as SetlistEntry[];
    const html = renderToStaticMarkup(<ShowHeader show={base} date="2026-06-26" setlist={one} experience="fancy" />);
    expect(html).toContain('class="yeti-tile');
    expect(html).toContain('<span class="yeti-tile-d">26</span>');
    expect(html).not.toContain("yeti-bubble");
  });
  it("lays the night's Bandcamp cover flat, linked to the release, when there is one", () => {
    const one = [{ uniqueId: "x", song: "Hot Tea", setNumber: "1", position: 1, trackTime: "8:00" }] as unknown as SetlistEntry[];
    const released = {
      ...base,
      artId: "3912345678",
      bandcampUrl: "https://goosetheband.bandcamp.com/album/2026-06-26-raleigh-nc",
    } as ShowDetail;
    const html = renderToStaticMarkup(<ShowHeader show={released} date="2026-06-26" setlist={one} experience="fancy" />);
    expect(html).toContain('src="https://f4.bcbits.com/img/a3912345678_16.jpg"');
    expect(html).toContain('alt="Cover of the Bandcamp release of Red Hat Amphitheater, 2026-06-26"');
    expect(html).toMatch(/<a href="https:\/\/goosetheband\.bandcamp\.com\/album\/2026-06-26-raleigh-nc"[^>]*><span class="yeti-tile yeti-cover/);
    expect(html).not.toContain("yeti-tile-d");
    expect(html).not.toContain("yeti-bubble");
  });
  it("shows the cover unlinked when the release URL fails the Bandcamp guard", () => {
    const one = [{ uniqueId: "x", song: "Hot Tea", setNumber: "1", position: 1, trackTime: "8:00" }] as unknown as SetlistEntry[];
    const odd = { ...base, artId: "3912345678", bandcampUrl: "https://evil.test/x" } as ShowDetail;
    const html = renderToStaticMarkup(<ShowHeader show={odd} date="2026-06-26" setlist={one} experience="fancy" />);
    expect(html).toContain("yeti-cover");
    expect(html).not.toContain("evil.test");
  });
  it("puts the show's poster in the pack while nothing is logged (never an empty bubble), and no listen buttons", () => {
    const html = renderToStaticMarkup(<ShowHeader show={base} date="2026-06-26" setlist={[]} experience="fancy" />);
    expect(html).toContain("yeti-card");
    expect(html).toMatch(/<div class="yeti-bubble"><span aria-hidden="true" class="yeti-tile yeti-poster">/);
    expect(html).not.toContain("yeti-bubble-empty");
    expect(html).toContain('<span class="yeti-poster-city" style="--chars:7">Raleigh</span>');
    expect(html).toContain('<span class="yeti-poster-region">NC</span>');
    expect(html).toContain('<span class="yeti-poster-date">fri · jun 26</span>');
    expect(html).toContain("No setlist in the ledger"); // 06/26/2026 is past
    expect(html).not.toContain("nugs-show");
  });
  it("prints the poster in sale only while the show is live", () => {
    const quiet = renderToStaticMarkup(<ShowHeader show={base} date="2026-06-26" setlist={[]} experience="fancy" />);
    expect(quiet).not.toContain("yeti-poster-now");
    const live = renderToStaticMarkup(<ShowHeader show={base} date="2026-06-26" setlist={[]} experience="fancy" live />);
    expect(live).toContain('class="yeti-tile yeti-poster yeti-poster-now"');
  });
  it("prints the country under the city outside the USA", () => {
    const abroad = { ...base, city: "Riviera Maya", state: null, country: "Mexico" } as ShowDetail;
    const html = renderToStaticMarkup(<ShowHeader show={abroad} date="2027-01-20" setlist={[]} experience="fancy" />);
    expect(html).toContain('<span class="yeti-poster-city" style="--chars:7">Riviera Maya</span>');
    expect(html).toContain('<span class="yeti-poster-region">Mexico</span>');
  });
});
