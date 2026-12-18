import { ImageResponse } from "next/og";
import { YETI_COLORS, YETI_PARTS } from "@/lib/yeti-mark";

// The yeti mark (lib/yeti-mark.ts, the same parts as icon.svg) on Yeti's night,
// the 3.0 edition's ground (the default edition, so the site's face).
// iOS applies its own corner mask, so the background stays solid and square.
export const size = { width: 180, height: 180 };
export const contentType = "image/png";

export default function AppleIcon() {
  const p = YETI_PARTS;
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          backgroundColor: YETI_COLORS.night,
        }}
      >
        <svg width="150" height="150" viewBox="0 0 32 32">
          <path d={p.head.d} fill={p.head.fill} />
          <path d={p.face.d} fill={p.face.fill} />
          {p.eyes.map((e) => (
            <ellipse key={e.cx} cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} fill={p.eyeFill} />
          ))}
          <path d={p.smile.d} fill="none" stroke={p.smile.stroke} strokeWidth={p.smile.width} strokeLinecap="round" />
        </svg>
      </div>
    ),
    size,
  );
}
