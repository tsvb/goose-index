/** Shared by the /stats hub (2.0 and 3.0) and the home page's debut finding. */

/** Debuts per year as a row of columns. The running year is dashed — it has
 * fewer because it isn't over, and a column that didn't say so would be an
 * accusation (the same rule the career chart follows). */
export function DebutColumns({
  data,
  thisYear,
  height = 36,
}: {
  data: { year: number; count: number }[];
  thisYear: number;
  /** Tallest column, in px: the /stats hub's shelf is 36, the home page's finding taller. */
  height?: number;
}) {
  if (data.length === 0) return null;
  const most = Math.max(1, ...data.map((d) => d.count));
  return (
    <div className="flex items-end gap-1" role="group" aria-label="Debuts per year">
      {data.map((d) => {
        const partial = d.year === thisYear;
        const h = Math.max(2, Math.round((d.count / most) * height));
        return (
          <span key={d.year} className="flex flex-1 flex-col items-center justify-end" title={`${d.year}: ${d.count} debuts`}>
            <span className="font-mono text-[0.55rem] leading-none text-faint">{d.count}</span>
            <span
              className="debut-col mt-0.5 block w-full"
              style={{
                height: h,
                background: partial ? "color-mix(in srgb, var(--steel) 22%, transparent)" : "var(--steel)",
                border: partial ? "1px dashed var(--steel)" : "none",
              }}
            />
            <span className="mt-1 font-mono text-[0.55rem] leading-none text-faint">{String(d.year).slice(2)}</span>
          </span>
        );
      })}
    </div>
  );
}
