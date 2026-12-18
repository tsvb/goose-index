// The site icon: a shaggy yeti head in snow, a night face mask, sale-yellow eyes
// and a snow smile, in Yeti's palette (docs/design/2026-11-18-yeti-design.md).
// Drawn on a 32-unit grid. app/icon.svg and app/favicon.ico are generated from
// this file by `npm run icons`; app/apple-icon.tsx draws the same parts.

export const YETI_COLORS = {
  night: "#0F1424",
  stock: "#1B2443",
  snow: "#E9EEF7",
  sale: "#F2E27A",
} as const;

const r2 = (n: number) => Math.round(n * 100) / 100;

/**
 * An ellipse whose outline breaks into one curved tuft per entry in `depths`
 * (clockwise from the top, each a fraction of the radius). Uneven depths and a
 * clockwise lean are what keep it reading as fur rather than a gear or a sun.
 */
function shag(cx: number, cy: number, rx: number, ry: number, depths: number[], rot: number) {
  const n = depths.length;
  const at = (a: number, r: number) => [r2(cx + Math.cos(a) * rx * r), r2(cy + Math.sin(a) * ry * r)];
  let d = "";
  for (let i = 0; i < n; i++) {
    const a0 = (i / n) * Math.PI * 2 - Math.PI / 2 + rot;
    const a1 = ((i + 1) / n) * Math.PI * 2 - Math.PI / 2 + rot;
    const [x0, y0] = at(a0, 1);
    const [x1, y1] = at(a1, 1);
    const [tx, ty] = at((a0 + a1) / 2 + 0.12, 1 + depths[i]);
    const [qx, qy] = at(a0 + 0.08, 1 + depths[i] * 0.35);
    if (i === 0) d += `M${x0} ${y0}`;
    d += `Q${qx} ${qy} ${tx} ${ty}L${x1} ${y1}`;
  }
  return d + "Z";
}

/** The yeti's parts, each with its fill or stroke, on the 32-unit grid. */
export const YETI_PARTS = {
  head: {
    d: shag(16, 17.2, 10.4, 10.2, [0.34, 0.2, 0.26, 0.16, 0.22, 0.12, 0.1, 0.12, 0.1, 0.2, 0.16, 0.24, 0.18, 0.3], -0.2),
    fill: YETI_COLORS.snow,
  },
  // The mask dips at the brow, the fur's widow's peak.
  face: {
    d: "M8.2 16.2C8.2 13.2 10.8 12.2 13 13 14.3 13.5 15.1 14.3 16 14.3S17.7 13.5 19 13C21.2 12.2 23.8 13.2 23.8 16.2 23.8 21.6 20.6 25.2 16 25.2S8.2 21.6 8.2 16.2Z",
    fill: YETI_COLORS.stock,
  },
  eyes: [
    { cx: 12.5, cy: 17.5, rx: 1.8, ry: 2 },
    { cx: 19.5, cy: 17.5, rx: 1.8, ry: 2 },
  ],
  eyeFill: YETI_COLORS.sale,
  smile: { d: "M12.4 21.4Q16 24.2 19.6 21.4", stroke: YETI_COLORS.snow, width: 1.5 },
} as const;

/** The yeti alone (no ground), as SVG markup on the 32-unit grid. */
export function yetiMarkup(): string {
  const p = YETI_PARTS;
  return [
    `<path d="${p.head.d}" fill="${p.head.fill}"/>`,
    `<path d="${p.face.d}" fill="${p.face.fill}"/>`,
    ...p.eyes.map((e) => `<ellipse cx="${e.cx}" cy="${e.cy}" rx="${e.rx}" ry="${e.ry}" fill="${p.eyeFill}"/>`),
    `<path d="${p.smile.d}" fill="none" stroke="${p.smile.stroke}" stroke-width="${p.smile.width}" stroke-linecap="round"/>`,
  ].join("\n  ");
}

/** app/icon.svg: the yeti on a rounded night tile. */
export function iconSvg(): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect width="32" height="32" rx="7" fill="${YETI_COLORS.night}"/>
  ${yetiMarkup()}
</svg>
`;
}
