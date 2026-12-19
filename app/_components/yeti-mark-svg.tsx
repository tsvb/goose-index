import { YETI_PARTS } from "@/lib/yeti-mark";

// The yeti mark (lib/yeti-mark.ts) as JSX, for the next/og images
// (apple-icon.tsx, opengraph-image.tsx). icon.svg is written from the same
// parts by `npm run icons`.
export function YetiMarkSvg({ size }: { size: number }) {
  const p = YETI_PARTS;
  return (
    <svg width={size} height={size} viewBox="0 0 32 32">
      <path d={p.head.d} fill={p.head.fill} />
      <path d={p.face.d} fill={p.face.fill} />
      {p.eyes.map((e) => (
        <ellipse key={e.cx} cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} fill={p.eyeFill} />
      ))}
      <path d={p.smile.d} fill="none" stroke={p.smile.stroke} strokeWidth={p.smile.width} strokeLinecap="round" />
    </svg>
  );
}
