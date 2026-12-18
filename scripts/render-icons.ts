// Writes app/icon.svg and app/favicon.ico from lib/yeti-mark.ts.
// Run after changing the mark: `npm run icons`. app/icon.test.ts fails if
// icon.svg has drifted from the module.
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import sharp from "sharp";
import { iconSvg } from "../lib/yeti-mark";

const APP = join(import.meta.dirname, "..", "app");
const ICO_SIZES = [16, 32, 48];

/** An ICO container around PNG images, one directory entry per size. */
function packIco(images: { size: number; png: Buffer }[]): Buffer {
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0); // reserved
  header.writeUInt16LE(1, 2); // type: icon
  header.writeUInt16LE(images.length, 4);
  let offset = 6 + 16 * images.length;
  const entries = images.map(({ size, png }) => {
    const e = Buffer.alloc(16);
    e.writeUInt8(size >= 256 ? 0 : size, 0); // width (0 means 256)
    e.writeUInt8(size >= 256 ? 0 : size, 1); // height
    e.writeUInt8(0, 2); // palette colors
    e.writeUInt8(0, 3); // reserved
    e.writeUInt16LE(1, 4); // color planes
    e.writeUInt16LE(32, 6); // bits per pixel
    e.writeUInt32LE(png.length, 8);
    e.writeUInt32LE(offset, 12);
    offset += png.length;
    return e;
  });
  return Buffer.concat([header, ...entries, ...images.map((i) => i.png)]);
}

async function main() {
  const svg = iconSvg();
  writeFileSync(join(APP, "icon.svg"), svg);

  // Rasterize well above the target size, then downsample, so 16px keeps clean edges.
  const images = await Promise.all(
    ICO_SIZES.map(async (size) => ({
      size,
      png: await sharp(Buffer.from(svg), { density: (72 * size * 8) / 32 })
        .resize(size, size)
        .png()
        .toBuffer(),
    })),
  );
  writeFileSync(join(APP, "favicon.ico"), packIco(images));
  console.log(`wrote app/icon.svg and app/favicon.ico (${ICO_SIZES.join(", ")}px)`);
}

main();
