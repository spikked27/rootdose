// Rebuild the Home Assistant brand files with Node.js and sharp.
const fs = require("node:fs");
const path = require("node:path");
const sharp = require("sharp");

const root = path.resolve(__dirname, "..");
const source = path.join(root, "brand");
const output = path.join(root, "custom_components", "rootdose", "brand");
const base = fs.readFileSync(path.join(source, "icon.svg"), "utf8");
const dark = base.replaceAll("#123A35", "#B5E8CC").replaceAll("#9FE2BF", "#153C34")
  .replaceAll("#FFD789", "#996119");

async function main() {
  fs.mkdirSync(output, { recursive: true });
  for (const [prefix, icon, ink] of [["", base, "#123A35"], ["dark_", dark, "#DDF7E6"]]) {
    const artwork = icon.split("</title>")[1].split("</svg>")[0];
    const logo = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 580 160">
  <title>RootDose wordmark</title>
  <g transform="scale(.625)">${artwork}</g>
  <text x="191" y="111" font-family="Arial, DejaVu Sans, sans-serif" font-weight="bold" font-size="88" fill="${ink}" letter-spacing="-4">RootDose</text>
</svg>
`;
    for (const [kind, svg, width] of [["icon", icon, 256], ["logo", logo, 580]]) {
      fs.writeFileSync(path.join(source, `${prefix}${kind}.svg`), svg);
      for (const scale of [1, 2]) {
        await sharp(Buffer.from(svg), { density: 72 * scale })
          .resize({ width: width * scale })
          .png({ compressionLevel: 9 })
          .toFile(path.join(output, `${prefix}${kind}${scale === 2 ? "@2x" : ""}.png`));
      }
    }
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
