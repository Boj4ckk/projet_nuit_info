// Pure corridor geometry, kept free of three.js so it stays unit-testable.

export const SEGMENT_LENGTH = 22;
const SEGMENT_PADDING = 3;
// Same-side pedestals closer than this would overlap.
const MIN_GAP = 1.8;
const SIDE_MIN = 1.7;
const SIDE_MAX = 2.4;

/**
 * FNV-1a mapped into [min, max): the room must look identical on every visit,
 * so the jury sees the layout we tested.
 * @param {string} key
 * @param {number} min
 * @param {number} max
 */
export function hashToRange(key, min, max) {
  let h = 0x811c9dc5;
  for (const ch of key) {
    h ^= ch.codePointAt(0);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return min + (h / 2 ** 32) * (max - min);
}

/** @param {string} range "2006-2015" */
export function parseRange(range) {
  const [start, end] = range.split('-').map(Number);
  return { start, end };
}

/**
 * Longitudinal position: walking east is walking from 2006 to 2046.
 * @param {number} year
 * @param {string} range
 * @param {number} segmentIndex
 */
export function yearToX(year, range, segmentIndex) {
  const { start, end } = parseRange(range);
  const t = end > start ? (year - start) / (end - start) : 0;
  return segmentIndex * SEGMENT_LENGTH + SEGMENT_PADDING + Math.min(Math.max(t, 0), 1) * (SEGMENT_LENGTH - 2 * SEGMENT_PADDING);
}

/**
 * @param {Array<{period: string, inventions: Array<{slug: string, name: string, year: number}>}>} timeline already grouped by the API
 * @param {Array<{id: string, range: string}>} periods
 * @returns {Array<{slug: string, name: string, year: number, x: number, z: number, segment: number}>}
 */
export function layoutRoom(timeline, periods) {
  const lastXBySide = new Map();
  return timeline.flatMap((seg) => {
    const segment = periods.findIndex((p) => p.id === seg.period);
    const range = periods[segment]?.range ?? '0-0';
    return seg.inventions.map((inv, i) => {
      // Alternating sides by order keeps same-year pieces from colliding.
      const side = i % 2 === 0 ? -1 : 1;
      const x = Math.max(yearToX(inv.year, range, segment), (lastXBySide.get(side) ?? -Infinity) + MIN_GAP);
      lastXBySide.set(side, x);
      return { slug: inv.slug, name: inv.name, year: inv.year, x, z: side * hashToRange(inv.slug, SIDE_MIN, SIDE_MAX), segment };
    });
  });
}

/**
 * @param {number} x
 * @param {number} count number of segments
 */
export const segmentAt = (x, count) => Math.min(Math.max(Math.floor(x / SEGMENT_LENGTH), 0), count - 1);
