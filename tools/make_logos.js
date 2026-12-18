// Build-time tool: turn the source SVG logos into tinted PNGs for Tkinter.
// Usage: node tools/make_logos.js <source-svg-dir> <output-dir>
const fs = require('fs');
const path = require('path');
const { Resvg } = require('@resvg/resvg-js');

const srcDir = process.argv[2];
const outDir = process.argv[3];
if (!srcDir || !outDir) {
  throw new Error('usage: node tools/make_logos.js <source-svg-dir> <output-dir>');
}
fs.mkdirSync(outDir, { recursive: true });

const brands = {
  windows: { file: 'windows.svg', brand: '#0078D4', ink: '#ffffff' },
  ubuntu: { file: 'ubuntu.svg', brand: '#E95420', ink: '#ffffff' },
  fedora: { file: 'fedora.svg', brand: '#51A2DA', ink: '#0b1117' },
  debian: { file: 'debian.svg', brand: '#A80030', ink: '#ffffff' },
  arch: { file: 'arch.svg', brand: '#1793D1', ink: '#ffffff' },
  mint: { file: 'mint.svg', brand: '#87CF3E', ink: '#101a0a' },
  manjaro: { file: 'manjaro.svg', brand: '#35BF5C', ink: '#08170d' },
  kali: { file: 'kali.svg', brand: '#557C94', ink: '#ffffff' },
  macos: { file: 'macos.svg', brand: '#9AA5B1', ink: '#12161a' },
};

function mix(a, b, amount) {
  const pa = a.replace('#', '');
  const pb = b.replace('#', '');
  const out = [0, 2, 4].map((i) =>
    Math.round(
      parseInt(pa.slice(i, i + 2), 16) +
        (parseInt(pb.slice(i, i + 2), 16) - parseInt(pa.slice(i, i + 2), 16)) * amount
    )
  );
  return '#' + out.map((v) => v.toString(16).padStart(2, '0')).join('');
}

function render(svg, color, size, out) {
  let text = fs.readFileSync(path.join(srcDir, svg), 'utf8');
  if (text.includes('fill="#0078d4"')) {
    text = text.replace('fill="#0078d4"', `fill="${color}"`);
  } else {
    text = text.replace('<svg ', `<svg fill="${color}" `);
  }
  const resvg = new Resvg(text, {
    fitTo: { mode: 'width', value: size },
    background: 'rgba(0,0,0,0)',
  });
  fs.writeFileSync(out, resvg.render().asPng());
}

for (const [name, cfg] of Object.entries(brands)) {
  const bg =
    cfg.ink.toLowerCase() === '#ffffff'
      ? mix(cfg.brand, '#000000', 0.16)
      : mix(cfg.brand, '#ffffff', 0.16);
  render(cfg.file, bg, 84, path.join(outDir, `${name}-bg.png`));
  render(cfg.file, cfg.ink, 18, path.join(outDir, `${name}-mark.png`));
}
console.log('Wrote logo PNGs to', outDir);
