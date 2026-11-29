import { sql } from "drizzle-orm";

/**
 * A show's number within its date — the `n` in `/shows/<date>?n=<n>`, and the
 * key every "which show that day" comparison uses.
 *
 * It is elgoose's show_order wherever that tells the day's shows apart, which
 * is nearly always. But elgoose files a few same-day pairs both as show 1, and
 * then show_order addresses neither: one page got both URLs and the other show
 * had none. On those dates only, the shows are numbered 1..n by
 * (show_order, has a setlist first, show_id). Setlist-first so the bare date
 * URL lands on the show there is something to read about; show_id after that
 * is arbitrary but stable. The number is an address, not a claim about which
 * show came first; copy that speaks of order (showOfDayLabel) reads the raw
 * show_order instead and stays silent on a tie. It can also move: log a first
 * setlist for a tied show whose sibling has none and the two swap URLs.
 *
 * `alias` is the name `shows` goes by in the surrounding query. It is spliced
 * in raw, so it must be a literal from the call site, never input.
 */
export function showOrdinalSql(alias: "shows" | "s" | "s2" = "shows") {
  const a = alias === "shows" ? `"shows"` : alias;
  // false sorts before true, so a show with a setlist comes first.
  const noSetlist = (t: string) => `not exists (select 1 from performances op where op.show_id = ${t}.show_id)`;
  return sql.raw(`(
    select case
      when count(*) = count(distinct coalesce(o.show_order, 1)) then coalesce(${a}.show_order, 1)
      else count(*) filter (
        where (coalesce(o.show_order, 1), ${noSetlist("o")}, o.show_id)
           <= (coalesce(${a}.show_order, 1), ${noSetlist(a)}, ${a}.show_id)
      )
    end::int
    from shows o where o.show_date = ${a}.show_date
  )`);
}
