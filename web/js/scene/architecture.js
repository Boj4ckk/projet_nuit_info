import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { wallSegments } from './layout.js';

const TILE = 2.5;
const WALL = 0.2;
const BASEBOARD = { h: 0.16, d: 0.035 };
const CORNICE = { h: 0.14, d: 0.06 };
const CASING = 0.14;
export const DOOR = { width: 2.4, height: 3.1 };

/**
 * Box whose UVs are scaled to world size: a tiled texture keeps the same grain on a 60 m wall and a 1 m pier.
 * @param {number} w @param {number} h @param {number} d
 * @param {number} x @param {number} y @param {number} z
 */
function box(w, h, d, x, y, z) {
  const g = new THREE.BoxGeometry(w, h, d);
  // BoxGeometry faces in order: ±x (d×h), ±y (w×d), ±z (w×h), 4 vertices each.
  const faceSize = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  const uv = g.attributes.uv;
  for (let i = 0; i < uv.count; i++) {
    const [fu, fv] = faceSize[Math.floor(i / 4)];
    uv.setXY(i, uv.getX(i) * fu / TILE, uv.getY(i) * fv / TILE);
  }
  g.translate(x, y, z);
  return g;
}

/**
 * Builds one wall: solid runs, lintels over doors, baseboards, cornices and door casings.
 * @param {{axis: 'x'|'z', fixed: number, from: number, to: number, height: number, doors: Array<{at: number}>}} wall
 * @param {{solid: THREE.BufferGeometry[], trim: THREE.BufferGeometry[]}} out
 */
function addWall({ axis, fixed, from, to, height, doors }, out) {
  const along = (start, end, h, y, depth) => {
    const len = end - start;
    const mid = (start + end) / 2;
    return axis === 'z' ? box(depth, h, len, fixed, y, mid) : box(len, h, depth, mid, y, fixed);
  };
  const openings = doors.map((d) => ({ at: d.at, width: DOOR.width }));
  for (const seg of wallSegments(from, to, openings)) {
    if (seg.lintel) {
      out.solid.push(along(seg.start, seg.end, height - DOOR.height, (height + DOOR.height) / 2, WALL));
      out.trim.push(
        along(seg.start - CASING, seg.start, DOOR.height, DOOR.height / 2, WALL + 0.06),
        along(seg.end, seg.end + CASING, DOOR.height, DOOR.height / 2, WALL + 0.06),
        along(seg.start - CASING, seg.end + CASING, CASING, DOOR.height + CASING / 2, WALL + 0.06),
      );
      continue;
    }
    out.solid.push(along(seg.start, seg.end, height, height / 2, WALL));
    out.trim.push(
      along(seg.start, seg.end, BASEBOARD.h, BASEBOARD.h / 2, WALL + 2 * BASEBOARD.d),
      along(seg.start, seg.end, CORNICE.h, height - CORNICE.h / 2, WALL + 2 * CORNICE.d),
    );
  }
}

/**
 * @typedef {{plaster: THREE.Material, trim: THREE.Material, floor: THREE.Material, ceiling: THREE.Material, skylight: THREE.Material}} ShellMaterials
 */

/**
 * A rectangular museum room: x in [-width/2, width/2], z from `front` (entrance) to `back`.
 * Every box of a kind is merged into one mesh: a whole room costs five draw calls.
 * @param {{width: number, front: number, back: number, height: number, skylight: {width: number, depth: number},
 *   doors: Array<{wall: 'front'|'back'|'left'|'right', at: number}>}} spec
 * @param {ShellMaterials} materials shared, owned by the caller
 * @returns {{meshes: THREE.Mesh[], dispose: () => void}}
 */
export function buildShell(spec, materials) {
  const { width, front, back, height } = spec;
  const depth = front - back;
  const midZ = (front + back) / 2;
  const doorsOn = (wall) => spec.doors.filter((d) => d.wall === wall);
  const out = { solid: [], trim: [] };
  addWall({ axis: 'z', fixed: -width / 2, from: back, to: front, height, doors: doorsOn('left') }, out);
  addWall({ axis: 'z', fixed: width / 2, from: back, to: front, height, doors: doorsOn('right') }, out);
  addWall({ axis: 'x', fixed: front, from: -width / 2, to: width / 2, height, doors: doorsOn('front') }, out);
  addWall({ axis: 'x', fixed: back, from: -width / 2, to: width / 2, height, doors: doorsOn('back') }, out);

  const floor = box(width, 0.1, depth, 0, -0.05, midZ);
  const ceiling = box(width, 0.1, depth, 0, height + 0.05, midZ);
  const sky = box(spec.skylight.width, 0.02, spec.skylight.depth, 0, height - 0.005, midZ);
  const merged = [mergeGeometries(out.solid), mergeGeometries(out.trim), floor, ceiling, sky];
  [...out.solid, ...out.trim].forEach((g) => g.dispose());
  const mats = [materials.plaster, materials.trim, materials.floor, materials.ceiling, materials.skylight];
  const meshes = merged.map((g, i) => new THREE.Mesh(g, mats[i]));
  return { meshes, dispose: () => merged.forEach((g) => g.dispose()) };
}
