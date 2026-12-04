import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { el } from '../html/dom.js';
import { createNavigator } from './navigator.js';
import { surface, parquet } from './textures.js';
import { approachPoint } from './layout.js';

const MAX_PIXEL_RATIO = 2;
const MAX_DT = 0.1;
const HOVER_RATE = 8;
const HOVER_GLOW = 0.35;
const AIM_RANGE = 14;

/** Materials shared by every space, created once per mount. */
function sharedMaterials() {
  const tex = {
    plaster: surface({ base: '#ddd5c7', grain: 12, seed: 1 }),
    ceiling: surface({ base: '#ebe6dd', grain: 6, seed: 2 }),
    stone: surface({ base: '#d8d2c8', veins: 'rgba(120,110,100,0.25)', veinCount: 18, grain: 12, seed: 3 }),
    floor: parquet(4),
  };
  const mats = {
    plaster: new THREE.MeshStandardMaterial({ map: tex.plaster, roughness: 0.95 }),
    ceiling: new THREE.MeshStandardMaterial({ map: tex.ceiling, roughness: 1 }),
    trim: new THREE.MeshStandardMaterial({ color: 0xc9c0b0, roughness: 0.55 }),
    floor: new THREE.MeshStandardMaterial({ map: tex.floor, roughness: 0.55 }),
    stone: new THREE.MeshStandardMaterial({ map: tex.stone, roughness: 0.3 }),
    skylight: new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xfaf6ee, emissiveIntensity: 0.9 }),
    gilt: new THREE.MeshStandardMaterial({ color: 0xb89a5e, roughness: 0.35, metalness: 0.7 }),
    wood: new THREE.MeshStandardMaterial({ color: 0x6b4a2e, roughness: 0.6 }),
  };
  return { mats, dispose: () => [...Object.values(tex), ...Object.values(mats)].forEach((x) => x.dispose()) };
}

/** Heads-up overlay: every readable word is DOM above the canvas, never text inside the 3D. */
function hud() {
  const ui = {
    canvas: el('canvas', { 'aria-hidden': 'true' }),
    reticle: el('div', { class: 'reticle', 'aria-hidden': 'true' }),
    aim: el('p', { class: 'aim', 'aria-live': 'polite' }),
    place: el('p', { class: 'place' }),
    era: el('p', { class: 'era', 'aria-live': 'polite' }),
    perf: el('p', { class: 'perf', 'aria-hidden': 'true' }),
    actions: el('div', { class: 'hud-actions' }),
    panel: el('div', { class: 'panel-slot' }),
  };
  ui.help = el('p', { class: 'help' }, 'Souris : regarder · ZQSD ou flèches : marcher · Clic : s’approcher · Échap : reculer · P : performances');
  ui.root = el('div', { class: 'museum3d' }, [ui.canvas, ui.reticle, ui.aim, el('div', { class: 'hud-top' }, [ui.place, ui.era, ui.actions]), ui.help, ui.perf, ui.panel]);
  return ui;
}

/** @param {THREE.WebGLRenderer} renderer */
function lighting(renderer, scene) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const env = pmrem.fromScene(new RoomEnvironment(renderer), 0.04).texture;
  scene.environment = env;
  scene.background = new THREE.Color(0xe9e4da);
  const sky = new THREE.DirectionalLight(0xffefd6, 1.3);
  sky.position.set(-3, 10, 4);
  scene.add(new THREE.HemisphereLight(0xf5f1ea, 0x6f5640, 0.6), sky);
  return () => { env.dispose(); pmrem.dispose(); };
}

/**
 * Mounts the immersive first-person museum in `host`.
 * @param {HTMLElement} host
 * @param {{onActivate: (data: Object, approach: () => void) => void, onBack: () => void}} hooks
 *   onActivate when the visitor clicks what they aim at, onBack on a second click while approached
 */
export function mountMuseum(host, { onActivate, onBack }) {
  const ui = hud();
  host.replaceChildren(ui.root);
  const renderer = new THREE.WebGLRenderer({ canvas: ui.canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, MAX_PIXEL_RATIO));
  // ACES avoids burnt whites on the bright plaster under the skylight.
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.82;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(65, 1, 0.05, 120);
  const releaseLights = lighting(renderer, scene);
  const shared = sharedMaterials();
  const nav = createNavigator(camera, ui.canvas);
  const ray = new THREE.Raycaster();
  ray.far = AIM_RANGE;
  const state = { space: null, hovered: null, raf: 0, last: 0, fps: 60, perf: true, bay: -2, periods: [] };

  const setHover = (mesh) => {
    if (mesh === state.hovered) return;
    state.hovered = mesh;
    ui.reticle.classList.toggle('on', Boolean(mesh));
    ui.aim.textContent = mesh ? mesh.userData.label : '';
  };

  /** Glow eases towards its target: an aimed piece warms up, never flips abruptly. */
  const animateGlow = (dt) => {
    let busy = false;
    for (const m of state.space?.interactables ?? []) {
      const goal = m === state.hovered ? HOVER_GLOW : 0;
      const mat = m.material;
      if (mat.emissiveIntensity === undefined || m.userData.kind !== 'piece') continue;
      const next = mat.emissiveIntensity + (goal - mat.emissiveIntensity) * Math.min(dt * HOVER_RATE, 1);
      mat.emissiveIntensity = Math.abs(next - goal) < 1e-3 ? goal : next;
      busy ||= mat.emissiveIntensity !== goal;
    }
    return busy;
  };

  const updateEra = () => {
    const bay = state.space.bayOf(camera.position.z);
    if (bay === state.bay) return;
    state.bay = bay;
    const p = state.periods[bay];
    ui.era.textContent = p ? `${p.label} · ${p.range}` : '';
  };

  const showPerf = (dt) => {
    state.fps += (1 / Math.max(dt, 1e-3) - state.fps) * 0.1;
    const r = renderer.info.render;
    ui.perf.textContent = `${Math.round(state.fps)} FPS · ${r.calls} DRAW CALLS · ${(r.triangles / 1000).toFixed(1)}K TRI`;
  };

  // Render on demand: once the camera rests and nothing animates, no frame is drawn (laptop battery).
  const frame = (now) => {
    const dt = Math.min((now - state.last) / 1000, MAX_DT);
    state.last = now;
    const moving = nav.update(dt);
    ray.setFromCamera({ x: 0, y: 0 }, camera);
    setHover(nav.isApproached() ? state.hovered : ray.intersectObjects(state.space.interactables, false)[0]?.object ?? null);
    const glowing = animateGlow(dt);
    updateEra();
    renderer.render(scene, camera);
    if (state.perf) showPerf(dt);
    state.raf = moving || glowing ? requestAnimationFrame(frame) : 0;
  };
  const wake = () => {
    if (state.raf || !state.space) return;
    state.last = performance.now();
    state.raf = requestAnimationFrame(frame);
  };

  const resize = () => {
    const { width, height } = ui.root.getBoundingClientRect();
    renderer.setSize(width, height, false);
    camera.aspect = width / Math.max(height, 1);
    camera.updateProjectionMatrix();
    wake();
  };
  const observer = new ResizeObserver(resize);
  observer.observe(ui.root);

  const approach = (mesh) => {
    const pos = mesh.getWorldPosition(new THREE.Vector3());
    const { rotationY, distance } = mesh.userData;
    const spot = approachPoint({ x: pos.x, z: pos.z, rotationY }, distance);
    // Look down at a pedestal, level at a framed piece.
    nav.approach(spot, rotationY, Math.atan2(pos.y - spot.y, distance));
    wake();
  };

  const onClick = () => {
    if (nav.isApproached()) onBack();
    else if (state.hovered) onActivate(state.hovered.userData, () => approach(state.hovered));
  };
  const onKey = (e) => {
    if (e.key.toLowerCase() === 'p' && !/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) {
      state.perf = !state.perf;
      ui.perf.hidden = !state.perf;
    }
    wake();
  };
  ui.canvas.addEventListener('click', onClick);
  ui.canvas.addEventListener('pointermove', wake);
  window.addEventListener('keydown', onKey);

  return {
    ui,
    /**
     * Swaps the current space (hall or gallery); only one is ever loaded.
     * @param {(mats: Object) => Object} build
     * @param {{title: string, periods?: Array<Object>}} meta
     */
    enter(build, meta) {
      if (state.space) {
        scene.remove(...state.space.objects);
        state.space.dispose();
      }
      state.space = build(shared.mats);
      scene.add(...state.space.objects);
      state.periods = meta.periods ?? [];
      state.bay = -2;
      ui.place.textContent = meta.title;
      ui.era.textContent = '';
      setHover(null);
      nav.place(state.space.start, state.space.yaw, state.space.bounds);
      wake();
    },
    /** Moves to the piece whose slug matches, as if the visitor had clicked it. */
    focus(slug) {
      const mesh = state.space?.interactables.find((m) => m.userData.slug === slug && m.userData.kind === 'piece');
      if (mesh) {
        setHover(mesh);
        approach(mesh);
      }
    },
    retreat() {
      const left = nav.retreat();
      wake();
      return left;
    },
    dispose() {
      cancelAnimationFrame(state.raf);
      observer.disconnect();
      ui.canvas.removeEventListener('click', onClick);
      ui.canvas.removeEventListener('pointermove', wake);
      window.removeEventListener('keydown', onKey);
      nav.dispose();
      if (state.space) state.space.dispose();
      shared.dispose();
      releaseLights();
      renderer.dispose();
      // Explicit context loss: browsers cap live WebGL contexts and a leak crashes the tab.
      renderer.forceContextLoss();
    },
  };
}
