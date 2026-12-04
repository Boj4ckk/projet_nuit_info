import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { buildShell, DOOR } from './architecture.js';
import { GALLERY, galleryLength, bayStartZ, layoutGallery, hashString } from './layout.js';
import { card, portal } from './textures.js';

const FRAME = { w: 1.7, h: 1.15, border: 0.08, depth: 0.06 };
const PEDESTAL = { w: 0.8, h: 0.9 };
const VITRINE = { w: 0.7, h: 0.7 };
const HALL = { width: 30, depth: 22, height: 6 };
const WALK_MARGIN = 0.8;

/**
 * One InstancedMesh per family (frames, pedestals, vitrines…): one draw call however many pieces.
 * @param {THREE.BufferGeometry} geometry
 * @param {THREE.Material} material
 * @param {Array<{x: number, y: number, z: number, rotationY?: number, scale?: number[]}>} placements
 */
function instanced(geometry, material, placements) {
  const mesh = new THREE.InstancedMesh(geometry, material, Math.max(placements.length, 1));
  mesh.count = placements.length;
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const up = new THREE.Vector3(0, 1, 0);
  placements.forEach((p, i) => {
    q.setFromAxisAngle(up, p.rotationY ?? 0);
    m.compose(new THREE.Vector3(p.x, p.y, p.z), q, new THREE.Vector3(...(p.scale ?? [1, 1, 1])));
    mesh.setMatrixAt(i, m);
  });
  return mesh;
}

/**
 * Canvas-textured material that can glow from its own image when aimed at.
 * @param {{own: Function}} t
 * @param {Object} spec card() spec
 * @param {number} [glow] resting emissive intensity
 */
function cardMaterial(t, spec, glow = 0) {
  const map = t.own(card(spec));
  return t.own(new THREE.MeshStandardMaterial({ map, emissiveMap: map, emissive: 0xffffff, emissiveIntensity: glow, roughness: 0.85 }));
}

/** Collects disposables so every space releases exactly what it created. */
function tracker() {
  const owned = [];
  return {
    own: (...items) => { owned.push(...items); return items[0]; },
    dispose: () => owned.forEach((o) => o.dispose()),
  };
}

/** Picture frame border: four boxes merged into one geometry, shared by every frame instance. */
function frameBorder() {
  const { w, h, border: b, depth: d } = FRAME;
  const parts = [
    new THREE.BoxGeometry(w + 2 * b, b, d).translate(0, (h + b) / 2, 0),
    new THREE.BoxGeometry(w + 2 * b, b, d).translate(0, -(h + b) / 2, 0),
    new THREE.BoxGeometry(b, h, d).translate(-(w + b) / 2, 0, 0),
    new THREE.BoxGeometry(b, h, d).translate((w + b) / 2, 0, 0),
  ];
  const merged = mergeGeometries(parts);
  parts.forEach((p) => p.dispose());
  return merged;
}

/**
 * Gallery of one room: four bays walked from 2006 to 2046, pieces placed from the API timeline.
 * @param {{slug: string, accent: string, timeline: Array<Object>}} room
 * @param {Array<{id: string, label: string, range: string}>} periods
 * @param {Object} mats shared materials
 * @param {{next?: {slug: string, name: string}}} links
 */
export function gallerySpace(room, periods, mats, links) {
  const t = tracker();
  const length = galleryLength(periods.length);
  const accent = new THREE.Color(room.accent);
  const shell = buildShell({
    width: GALLERY.width, front: 0, back: -length, height: GALLERY.height,
    skylight: { width: 2.4, depth: length - 2 },
    doors: [{ wall: 'front', at: 0 }, ...(links.next ? [{ wall: 'back', at: 0 }] : [])],
  }, mats);
  t.own(shell);

  const items = layoutGallery(room.timeline, periods);
  const framed = items.filter((i) => i.kind !== 'center');
  const centred = items.filter((i) => i.kind === 'center');
  const borderGeo = t.own(frameBorder());
  const accentMat = t.own(new THREE.MeshStandardMaterial({ color: accent, emissive: accent, emissiveIntensity: 0.6, roughness: 0.4 }));
  // Plain transparency, not transmission: transmission adds a full extra render pass per frame.
  const glass = t.own(new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.05, metalness: 0, transparent: true, opacity: 0.18, depthWrite: false }));
  const unitBox = t.own(new THREE.BoxGeometry(1, 1, 1));

  const fixtures = [
    instanced(borderGeo, mats.gilt, framed),
    instanced(unitBox, mats.stone, centred.map((c) => ({ x: c.x, y: PEDESTAL.h / 2, z: c.z, scale: [PEDESTAL.w, PEDESTAL.h, PEDESTAL.w] }))),
    instanced(unitBox, glass, centred.map((c) => ({ x: c.x, y: PEDESTAL.h + VITRINE.h / 2, z: c.z, scale: [VITRINE.w, VITRINE.h, VITRINE.w] }))),
    instanced(t.own(new THREE.IcosahedronGeometry(0.17, 0)), accentMat, centred.map((c) => ({ x: c.x, y: PEDESTAL.h + 0.33, z: c.z, rotationY: hashString(c.slug) % 6 }))),
    // Period thresholds: accent band on the floor and an arch, so crossing into a new era is visible.
    instanced(unitBox, accentMat, periods.slice(1).map((_, i) => ({ x: 0, y: 0.006, z: bayStartZ(i + 1), scale: [GALLERY.width - 0.4, 0.01, 0.12] }))),
    instanced(unitBox, mats.trim, periods.slice(1).flatMap((_, i) => [-1, 1].map((side) => ({ x: side * (GALLERY.width / 2 - 0.35), y: GALLERY.height / 2, z: bayStartZ(i + 1), scale: [0.5, GALLERY.height, 0.5] })))),
  ];

  // Canvases and plaques carry unique textures, so they are the only per-piece meshes.
  const canvasGeo = t.own(new THREE.PlaneGeometry(FRAME.w, FRAME.h));
  const plaqueGeo = t.own(new THREE.PlaneGeometry(0.5, 0.25));
  const interactables = items.map((it) => {
    const isFrame = it.kind !== 'center';
    const kicker = String(it.year);
    const material = isFrame
      ? cardMaterial(t, { kicker, title: it.name, accent: room.accent, tone: 'dark', seed: hashString(it.slug), width: 768, height: 520 })
      : cardMaterial(t, { kicker, title: it.name, accent: room.accent, tone: 'light' });
    const mesh = new THREE.Mesh(isFrame ? canvasGeo : plaqueGeo, material);
    mesh.position.set(it.x, isFrame ? it.y : PEDESTAL.h * 0.62, isFrame ? it.z : it.z + PEDESTAL.w / 2 + 0.005);
    if (isFrame) mesh.position.x += Math.sign(-it.x) * (FRAME.depth / 2 + 0.005);
    mesh.rotation.y = it.rotationY;
    mesh.userData = { kind: 'piece', slug: it.slug, label: it.name, year: it.year, rotationY: it.rotationY, distance: isFrame ? 2.4 : 1.7 };
    return mesh;
  });

  const exits = links.next ? [doorPortal(t, { x: 0, z: -length + 0.12, rotationY: 0, color: accent }, { kind: 'room', slug: links.next.slug, label: `Salle suivante : ${links.next.name}` })] : [];

  return {
    objects: [...shell.meshes, ...fixtures, ...interactables, ...exits],
    interactables: [...interactables, ...exits],
    start: { x: 0, z: -1.5 },
    yaw: 0,
    bounds: { minX: -GALLERY.width / 2 + WALK_MARGIN, maxX: GALLERY.width / 2 - WALK_MARGIN, minZ: -length + WALK_MARGIN, maxZ: -0.6 },
    bayOf: (z) => Math.min(Math.max(Math.floor((-z - GALLERY.entrance) / GALLERY.bay), 0), periods.length - 1),
    dispose: () => {
      fixtures.forEach((f) => f.dispose());
      t.dispose();
    },
  };
}

/**
 * Glowing plane filling a door opening: the visible, aimable way into another space.
 * @param {{own: Function}} t
 * @param {{x: number, z: number, rotationY: number, color: THREE.Color}} at
 * @param {{kind: string, slug?: string, label: string}} data
 */
function doorPortal(t, at, data) {
  const map = t.own(portal(`#${at.color.getHexString()}`));
  const mat = t.own(new THREE.MeshBasicMaterial({ map }));
  const mesh = new THREE.Mesh(t.own(new THREE.PlaneGeometry(DOOR.width, DOOR.height)), mat);
  mesh.position.set(at.x, DOOR.height / 2, at.z);
  mesh.rotation.y = at.rotationY;
  mesh.userData = { ...data, rotationY: at.rotationY, distance: 3 };
  return mesh;
}

/** Evenly spread door centres along the back wall of the hall. */
const doorXs = (count) => Array.from({ length: count }, (_, i) => -HALL.width / 2 + (HALL.width / count) * (i + 0.5));

/**
 * Central hall: one door per room on the back wall, the guardian's desk aside — a wing, never a gate.
 * @param {{rooms: Array<{slug: string, name: string, tagline: string, glyph: string, accent: string}>}} museum
 * @param {Object} mats shared materials
 */
export function hallSpace(museum, mats) {
  const t = tracker();
  const back = -HALL.depth;
  const xs = doorXs(museum.rooms.length);
  const shell = buildShell({
    width: HALL.width, front: 0, back, height: HALL.height,
    skylight: { width: 10, depth: 10 },
    doors: xs.map((x) => ({ wall: 'back', at: x })),
  }, mats);
  t.own(shell);
  const unitBox = t.own(new THREE.BoxGeometry(1, 1, 1));

  const portals = museum.rooms.map((r, i) => doorPortal(t, { x: xs[i], z: back + 0.12, rotationY: 0, color: new THREE.Color(r.accent) }, { kind: 'room', slug: r.slug, label: `${r.glyph} ${r.name} — ${r.tagline}` }));
  const signGeo = t.own(new THREE.PlaneGeometry(DOOR.width + 0.3, (DOOR.width + 0.3) / 2));
  // Accent as a lintel band and a floor strip: identity colours never carry text (contrast).
  const accents = museum.rooms.flatMap((r, i) => {
    const mat = t.own(new THREE.MeshStandardMaterial({ color: r.accent, emissive: r.accent, emissiveIntensity: 0.5 }));
    const band = new THREE.Mesh(unitBox, mat);
    band.scale.set(DOOR.width + 0.3, 0.1, 0.06);
    band.position.set(xs[i], DOOR.height + 0.3, back + 0.14);
    const signMesh = new THREE.Mesh(signGeo, cardMaterial(t, { kicker: `${r.glyph}  ${r.tagline}`, title: r.name, accent: r.accent, tone: 'dark' }, 0.35));
    signMesh.position.set(xs[i], DOOR.height + 1.15, back + 0.13);
    const strip = new THREE.Mesh(unitBox, mat);
    strip.scale.set(DOOR.width, 0.01, 1.6);
    strip.position.set(xs[i], 0.006, back + 1);
    return [band, signMesh, strip];
  });

  const desk = new THREE.Group();
  const counter = new THREE.Mesh(unitBox, mats.stone);
  counter.scale.set(3.2, 1.1, 0.9);
  counter.position.y = 0.55;
  const top = new THREE.Mesh(unitBox, mats.gilt);
  top.scale.set(3.4, 0.06, 1.05);
  top.position.y = 1.13;
  const sign = new THREE.Mesh(t.own(new THREE.PlaneGeometry(1.6, 0.8)), cardMaterial(t, { kicker: 'Poste de vérification', title: 'Signer le registre', accent: '#e0bf74', tone: 'light' }, 0.2));
  sign.position.set(0, 1.9, -0.2);
  desk.add(counter, top, sign);
  // Inside the bounded gaze from the entrance: visible at once, yet off the path to the rooms.
  desk.position.set(7, 0, -8);
  desk.rotation.y = -0.35;
  sign.userData = { kind: 'guardian', label: 'Poste de vérification — signer le registre', rotationY: -0.35, distance: 2.8 };
  counter.userData = sign.userData;

  const benches = instanced(unitBox, mats.wood, [-6, 0].flatMap((x) => [
    { x, y: 0.42, z: -9, scale: [2.4, 0.08, 0.6] },
    { x: x - 1, y: 0.2, z: -9, scale: [0.1, 0.4, 0.5] },
    { x: x + 1, y: 0.2, z: -9, scale: [0.1, 0.4, 0.5] },
  ]));

  return {
    objects: [...shell.meshes, ...portals, ...accents, desk, benches],
    interactables: [...portals, sign, counter],
    start: { x: 0, z: -1.5 },
    yaw: 0,
    bounds: { minX: -HALL.width / 2 + WALK_MARGIN, maxX: HALL.width / 2 - WALK_MARGIN, minZ: back + WALK_MARGIN, maxZ: -0.6 },
    bayOf: () => -1,
    dispose: () => {
      benches.dispose();
      t.dispose();
    },
  };
}
