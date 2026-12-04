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
      const light = 27 + rand() * 6;
      g.fillStyle = `hsl(26, 34%, ${light}%)`;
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

const SERIF = 'Georgia, "Times New Roman", serif';

const TONES = {
  light: { ground: '#f4efe6', kicker: '#6b6256', title: '#1d1a16' },
  dark: { ground: '#14161c', kicker: '#e0bf74', title: '#f4efe6' },
};

/** Seeded abstract motif (arcs and rules in the accent): each piece gets its own image, no real artwork. */
function motif(g, w, h, accent, seed) {
  const rand = seededRandom(seed);
  const glow = g.createRadialGradient(w * 0.75, h * 0.3, 10, w * 0.75, h * 0.3, w * 0.8);
  glow.addColorStop(0, `${accent}66`);
  glow.addColorStop(1, 'transparent');
  g.fillStyle = glow;
  g.fillRect(0, 0, w, h);
  g.strokeStyle = `${accent}aa`;
  for (let i = 0; i < 7; i++) {
    g.lineWidth = 1 + rand() * 3;
    g.beginPath();
    g.arc(w * (0.55 + rand() * 0.4), h * (0.1 + rand() * 0.5), 30 + rand() * 160, rand() * Math.PI, Math.PI * (1 + rand()));
    g.stroke();
  }
}

/**
 * Text card drawn on canvas: year and title only, everything readable lives in the DOM cartel.
 * @param {{kicker: string, title: string, accent: string, tone: 'light'|'dark', seed?: number, width?: number, height?: number}} spec
 *   title comes from the API, never hardcoded
 */
export function card({ kicker, title, accent, tone, seed, width = 512, height = 256 }) {
  const palette = TONES[tone];
  const { c, g } = canvas2d(width, height);
  g.fillStyle = palette.ground;
  g.fillRect(0, 0, width, height);
  if (seed !== undefined) motif(g, width, height, accent, seed);
  g.fillStyle = accent;
  g.fillRect(36, height - 216, 6, 176);
  g.fillStyle = palette.kicker;
  g.font = `600 34px ${SERIF}`;
  g.fillText(kicker, 64, height - 172);
  g.fillStyle = palette.title;
  g.font = `600 38px ${SERIF}`;
  wrapText(g, title, 64, height - 116, width - 100, 46, 2);
  const tx = toTexture(c);
  tx.wrapS = THREE.ClampToEdgeWrapping;
  tx.wrapT = THREE.ClampToEdgeWrapping;
  return tx;
}

/**
 * Doorway glow: dark at the top, the room's accent rising from the floor, like light spilling from the next room.
 * @param {string} accent
 */
export function portal(accent) {
  const { c, g } = canvas2d(64, 256);
  const grad = g.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, '#0e1014');
  grad.addColorStop(0.55, '#1b1e26');
  grad.addColorStop(1, accent);
  g.fillStyle = grad;
  g.fillRect(0, 0, 64, 256);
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
