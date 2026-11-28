import { sql } from "drizzle-orm";

/**
 * A show's number within its date — the `n` in `/shows/<date>?n=<n>`, and the
 * key every "which show that day" comparison uses.
 *
 * It is elgoose's show_order wherever that tells the day's shows apart, which
 * is nearly always. But elgoose files a few same-day pairs both as show 1, and
 * then show_order addresses neither: one page got both URLs and the other show
 * had none. On those dates only, the shows are numbered 1..n by
 * (show_order, show_id) — an arbitrary but stable tie-break. That number is an
 * address, not a claim about which show came first; copy that speaks of order
 * (showOfDayLabel) reads the raw show_order instead and stays silent on a tie.
 *
 * `alias` is the name `shows` goes by in the surrounding query. It is spliced
 * in raw, so it must be a literal from the call site, never input.
 */
export function showOrdinalSql(alias: "shows" | "s" | "s2" = "shows") {
  const a = alias === "shows" ? `"shows"` : alias;
  return sql.raw(`(
    select case
      when count(*) = count(distinct coalesce(o.show_order, 1)) then coalesce(${a}.show_order, 1)
      else count(*) filter (
        where (coalesce(o.show_order, 1), o.show_id) <= (coalesce(${a}.show_order, 1), ${a}.show_id)
      )
    end::int
    from shows o where o.show_date = ${a}.show_date
  )`);
}
