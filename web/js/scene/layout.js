// Pure museum geometry, free of three.js so it stays unit-testable.

/** Gallery proportions in metres: generous ceiling and wide aisle make the space read as a museum. */
export const GALLERY = { width: 9, height: 4.6, entrance: 5, bay: 14 };
export const EYE_HEIGHT = 1.6;
export const FRAME_CENTER_Y = 1.55;
const BAY_PADDING = 2.5;
const MIN_GAP = 2.6;
const WALL_INSET = 0.08;
const KINDS = ['left', 'right', 'center'];

/**
 * FNV-1a 32-bit hash.
 * @param {string} key
 */
export function hashString(key) {
  let h = 0x811c9dc5;
  for (const ch of key) {
    h ^= ch.codePointAt(0);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h;
}

/**
 * Seeded PRNG (mulberry32): procedural textures and layouts are identical on every visit,
 * so the jury sees exactly what we tested.
 * @param {number} seed
 * @returns {() => number} values in [0, 1)
 */
export function seededRandom(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** @param {string} range "2006-2015" */
export function parseRange(range) {
  const [start, end] = range.split('-').map(Number);
  return { start, end };
}

/** @param {number} bays */
export const galleryLength = (bays) => GALLERY.entrance + bays * GALLERY.bay;

/** Z where a bay starts; walking forward (towards -Z) is walking from 2006 to 2046. */
export const bayStartZ = (index) => -(GALLERY.entrance + index * GALLERY.bay);

/**
 * @param {number} year
 * @param {string} range
 * @param {number} bay
 */
export function yearToZ(year, range, bay) {
  const { start, end } = parseRange(range);
  const t = end > start ? Math.min(Math.max((year - start) / (end - start), 0), 1) : 0;
  return bayStartZ(bay) - BAY_PADDING - t * (GALLERY.bay - 2 * BAY_PADDING);
}

const PLACEMENT = {
  left: { x: -GALLERY.width / 2 + WALL_INSET, y: FRAME_CENTER_Y, rotationY: Math.PI / 2 },
  right: { x: GALLERY.width / 2 - WALL_INSET, y: FRAME_CENTER_Y, rotationY: -Math.PI / 2 },
  center: { x: 0, y: 1.15, rotationY: 0 },
};

/**
 * @typedef {{slug: string, name: string, year: number, kind: 'left'|'right'|'center',
 *   x: number, y: number, z: number, rotationY: number, bay: number}} Placement
 */

/**
 * Places every piece of a room along the gallery.
 * @param {Array<{period: string, inventions: Array<{slug: string, name: string, year: number}>}>} timeline already grouped by the API
 * @param {Array<{id: string, range: string}>} periods
 * @returns {Placement[]}
 */
export function layoutGallery(timeline, periods) {
  const lastZByKind = new Map();
  return timeline.flatMap((seg) => {
    const bay = periods.findIndex((p) => p.id === seg.period);
    const range = periods[bay]?.range ?? '0-0';
    return seg.inventions.map((inv, i) => {
      const kind = KINDS[(i + hashString(inv.slug)) % KINDS.length];
      // Same-wall pieces from the same year would overlap: push them further down the gallery.
      const z = Math.min(yearToZ(inv.year, range, bay), (lastZByKind.get(kind) ?? Infinity) - MIN_GAP);
      lastZByKind.set(kind, z);
      return { slug: inv.slug, name: inv.name, year: inv.year, kind, z, bay, ...PLACEMENT[kind] };
    });
  });
}

/**
 * @param {number} z
 * @param {number} bays
 */
export const bayAt = (z, bays) => Math.min(Math.max(Math.floor((-z - GALLERY.entrance) / GALLERY.bay), 0), bays - 1);

/**
 * Splits a wall into solid runs and door lintels, so openings need no boolean geometry.
 * @param {number} from wall start along its axis
 * @param {number} to wall end along its axis
 * @param {Array<{at: number, width: number}>} doors openings centred on `at`
 * @returns {Array<{start: number, end: number, lintel: boolean}>}
 */
export function wallSegments(from, to, doors) {
  const segments = [];
  let cursor = from;
  for (const d of [...doors].sort((a, b) => a.at - b.at)) {
    const left = d.at - d.width / 2;
    if (left > cursor) segments.push({ start: cursor, end: left, lintel: false });
    segments.push({ start: left, end: left + d.width, lintel: true });
    cursor = left + d.width;
  }
  if (to > cursor) segments.push({ start: cursor, end: to, lintel: false });
  return segments;
}

/**
 * Viewing spot in front of a piece, along its normal.
 * @param {{x: number, z: number, rotationY: number}} p
 * @param {number} distance
 */
export const approachPoint = (p, distance) => ({
  x: p.x + Math.sin(p.rotationY) * distance,
  y: EYE_HEIGHT,
  z: p.z + Math.cos(p.rotationY) * distance,
});
