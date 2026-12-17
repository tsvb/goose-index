import type { Metadata } from "next";
import { getExperience, type EditionProps } from "@/lib/experience.server";
import { canonicalUrl } from "@/lib/site";
import { loadHome } from "./_home/data";
import { FancyHome } from "./_home/fancy";
import { FunctionalHome } from "./_home/functional";
import { MinimalHome } from "./_home/minimal";

// Tonight's show, the countdown to the next one, and on-this-day turn over at
// midnight ET, so the cached home page lives five minutes rather than the
// layout's hour.
export const revalidate = 300;

export const metadata: Metadata = {
  alternates: { canonical: canonicalUrl("/") },
};

/**
 * Home answers one question — what's going on with Goose right now? — the
 * same way in every edition: the calendar (tonight, the next show, or the
 * last one), where the band left off, which songs have been gone longer than
 * ever, two findings, then on this day and what's coming up. The data is one
 * load (`loadHome`); each edition lays it out its own way.
 */
export default async function Home({ params }: EditionProps) {
  const [d, experience] = await Promise.all([loadHome(), getExperience(params)]);
  if (experience === "minimal") return <MinimalHome d={d} />;
  if (experience === "fancy") return <FancyHome d={d} />;
  return <FunctionalHome d={d} />;
}
