import { ImageResponse } from "next/og";
import { YetiMarkSvg } from "@/app/_components/yeti-mark-svg";
import { YETI_COLORS } from "@/lib/yeti-mark";

// The yeti mark (lib/yeti-mark.ts, the same parts as icon.svg) on Yeti's night,
// the 3.0 edition's ground (the default edition, so the site's face).
// iOS applies its own corner mask, so the background stays solid and square.
export const size = { width: 180, height: 180 };
export const contentType = "image/png";

export default function AppleIcon() {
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
        <YetiMarkSvg size={150} />
      </div>
    ),
    size,
  );
}
