import Link from "@/app/_components/link";
import { clsx } from "@/app/_components/clsx";
import type { TourLine } from "@/lib/home";

/** The tour line under the next show (2.0 and 3.0), its tour name linked. */
export function TourSentence({ line, className }: { line: TourLine; className?: string }) {
  return (
    <p className={clsx("text-[0.85rem] leading-relaxed text-muted", className)}>
      {line.before}
      <Link href={`/tours/${line.tour.tourId}`} className="text-ink underline underline-offset-4">
        {line.tour.name}
      </Link>
      {line.after}
    </p>
  );
}
