import * as THREE from 'three';
import { seededRandom } from './layout.js';

const SIZE = 512;

/** @param {HTMLCanvasElement} canvas */
function toTexture(canvas) {
  const tx = new THREE.CanvasTexture(canvas);
  // Without sRGB the whole museum looks washed out.
  tx.colorSpace = THREE.SRGBColorSpace;
  tx.wrapS = THREE.RepeatWrapping;
  tx.wrapT = THREE.RepeatWrapping;
  tx.anisotropy = 4;
  return tx;
}

/** @param {number} w @param {number} h */
function canvas2d(w, h) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return { c, g: c.getContext('2d') };
}

/** Per-pixel noise at low alpha: the cheapest way to kill the plastic look. */
function addGrain(g, rand, amount) {
  const img = g.getImageData(0, 0, SIZE, SIZE);
  for (let i = 0; i < img.data.length; i += 4) {
    const n = (rand() - 0.5) * amount;
    img.data[i] += n;
    img.data[i + 1] += n;
    img.data[i + 2] += n;
  }
  g.putImageData(img, 0, 0);
}

/**
 * Procedural stone or plaster, seeded so it is identical on every load. Zero network.
 * @param {{base: string, veins?: string, veinCount?: number, grain: number, seed: number}} spec
 * @returns {THREE.CanvasTexture}
 */
export function surface({ base, veins, veinCount = 0, grain, seed }) {
  const rand = seededRandom(seed);
  const { c, g } = canvas2d(SIZE, SIZE);
  g.fillStyle = base;
  g.fillRect(0, 0, SIZE, SIZE);
  if (veins) {
    // A few soft curves break the flatness without reading as a pattern.
    g.strokeStyle = veins;
    g.lineWidth = 1.2;
    for (let i = 0; i < veinCount; i++) {
      let x = rand() * SIZE;
      let y = rand() * SIZE;
      g.beginPath();
      g.moveTo(x, y);
      for (let s = 0; s < 6; s++) {
        x += (rand() - 0.5) * 120;
        y += (rand() - 0.5) * 120;
        g.lineTo(x, y);
      }
      g.stroke();
    }
  }
  addGrain(g, rand, grain);
  return toTexture(c);
}

/**
 * Oak parquet: staggered planks with per-plank tone, so the floor reads as wood, not as a stripe.
 * @param {number} seed
 */
export function parquet(seed) {
  const rand = seededRandom(seed);
  const { c, g } = canvas2d(SIZE, SIZE);
  const plankW = SIZE / 8;
  const plankH = SIZE / 2;
  for (let col = 0; col < 8; col++) {
    const offset = (col % 2) * plankH / 2;
    for (let row = -1; row < 3; row++) {
      const light = 38 + rand() * 10;
      g.fillStyle = `hsl(30, 38%, ${light}%)`;
      g.fillRect(col * plankW, row * plankH + offset, plankW, plankH);
      g.strokeStyle = 'rgba(40, 24, 12, 0.55)';
      g.strokeRect(col * plankW + 0.5, row * plankH + offset + 0.5, plankW - 1, plankH - 1);
    }
  }
  g.globalAlpha = 0.12;
  g.strokeStyle = '#3b2412';
  for (let i = 0; i < 90; i++) {
    const x = rand() * SIZE;
    g.beginPath();
    g.moveTo(x, rand() * SIZE);
    g.lineTo(x + (rand() - 0.5) * 4, rand() * SIZE);
    g.stroke();
  }
  g.globalAlpha = 1;
  addGrain(g, rand, 14);
  return toTexture(c);
}

/**
 * Plaque under a piece: year and title only, the readable text lives in the DOM cartel.
 * @param {number} year
 * @param {string} title from the API, never hardcoded
 * @param {string} accent room identity colour, used as a rule only
 */
export function plaque(year, title, accent) {
  const { c, g } = canvas2d(512, 256);
  g.fillStyle = '#f4efe6';
  g.fillRect(0, 0, 512, 256);
  g.fillStyle = accent;
  g.fillRect(36, 40, 6, 176);
  g.fillStyle = '#5b5348';
  g.font = '600 34px Georgia, "Times New Roman", serif';
  g.fillText(String(year), 64, 84);
  g.fillStyle = '#1d1a16';
  g.font = '600 38px Georgia, "Times New Roman", serif';
  wrapText(g, title, 64, 140, 420, 46, 2);
  const tx = toTexture(c);
  tx.wrapS = THREE.ClampToEdgeWrapping;
  tx.wrapT = THREE.ClampToEdgeWrapping;
  return tx;
}

/** Greedy word wrap with an ellipsis on the last allowed line. */
function wrapText(g, text, x, y, maxWidth, lineHeight, maxLines) {
  const words = text.split(' ');
  let line = '';
  let lines = 0;
  for (let i = 0; i < words.length && lines < maxLines; i++) {
    const probe = line ? `${line} ${words[i]}` : words[i];
    if (g.measureText(probe).width <= maxWidth || !line) {
      line = probe;
      continue;
    }
    const last = lines === maxLines - 1;
    g.fillText(last ? `${line}…` : line, x, y + lines * lineHeight);
    lines += 1;
    line = last ? '' : words[i];
  }
  if (line && lines < maxLines) g.fillText(line, x, y + lines * lineHeight);
}
