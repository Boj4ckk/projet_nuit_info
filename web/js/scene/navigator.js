import * as THREE from 'three';
import { EYE_HEIGHT } from './layout.js';

// Bounded on purpose: the visitor can never get lost and always drifts back to the axis.
const YAW_LIMIT = 0.85;
const PITCH_LIMIT = 0.3;
const APPROACH_LOOK = 0.15;
const LOOK_DAMPING = 4;
const MOVE_DAMPING = 6;
const APPROACH_SPEED = 2.6;
const WALK_SPEED = 3.2;
const SETTLED = 1e-3;

const KEYS = {
  z: [0, 1], w: [0, 1], arrowup: [0, 1],
  s: [0, -1], arrowdown: [0, -1],
  q: [-1, 0], a: [-1, 0], arrowleft: [-1, 0],
  d: [1, 0], arrowright: [1, 0],
};

/** Typing in the cartel or the guardian must not walk the visitor away. */
const isTyping = (e) => /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target?.tagName ?? '');

/** Frame-rate independent damping factor; the clamp keeps it stable after a long frame. */
const damp = (rate, dt) => Math.min(dt * rate, 1);

/**
 * First-person camera: mouse-driven, damped gaze plus keyboard walking at fixed eye height.
 * @param {THREE.PerspectiveCamera} camera
 * @param {HTMLElement} surface element receiving pointer input
 * @returns {{update: (dt: number) => boolean, place: (p: {x: number, z: number}, yaw: number, bounds: Object) => void,
 *   approach: (p: {x: number, y: number, z: number}, yaw: number) => void, retreat: () => boolean, dispose: () => void}}
 */
export function createNavigator(camera, surface) {
  const s = {
    pos: new THREE.Vector3(0, EYE_HEIGHT, 0), vel: new THREE.Vector3(), yaw: 0, pitch: 0,
    baseYaw: 0, pointer: { x: 0, y: 0 }, keys: new Set(), bounds: null, target: null, back: null,
  };

  const lookTarget = () => {
    const focusYaw = s.target ? s.target.yaw : s.baseYaw;
    const focusPitch = s.target ? s.target.pitch : 0;
    const reach = s.target ? APPROACH_LOOK : 1;
    return { yaw: focusYaw - s.pointer.x * YAW_LIMIT * reach, pitch: focusPitch - s.pointer.y * PITCH_LIMIT * reach };
  };

  const walkInput = () => {
    let fx = 0;
    let fz = 0;
    for (const k of s.keys) {
      fx += KEYS[k][0];
      fz += KEYS[k][1];
    }
    const forward = new THREE.Vector3(-Math.sin(s.yaw), 0, -Math.cos(s.yaw));
    const right = new THREE.Vector3(-forward.z, 0, forward.x);
    return forward.multiplyScalar(fz).add(right.multiplyScalar(fx)).normalize().multiplyScalar(WALK_SPEED);
  };

  const clampToBounds = () => {
    if (!s.bounds) return;
    s.pos.x = Math.min(Math.max(s.pos.x, s.bounds.minX), s.bounds.maxX);
    s.pos.z = Math.min(Math.max(s.pos.z, s.bounds.minZ), s.bounds.maxZ);
  };

  /** Glides towards a viewing spot (approach) or back to where the visitor stood (retreat). */
  const glide = (dt) => {
    const goal = s.target ?? s.back;
    s.pos.lerp(goal.pos, damp(APPROACH_SPEED, dt));
    if (!s.target && s.pos.distanceTo(goal.pos) < 0.02) s.back = null;
  };

  const update = (dt) => {
    const look = lookTarget();
    s.yaw += (look.yaw - s.yaw) * damp(LOOK_DAMPING, dt);
    s.pitch += (look.pitch - s.pitch) * damp(LOOK_DAMPING, dt);
    if (s.target || s.back) glide(dt);
    else {
      s.vel.lerp(s.keys.size ? walkInput() : new THREE.Vector3(), damp(MOVE_DAMPING, dt));
      s.pos.addScaledVector(s.vel, dt);
      clampToBounds();
    }
    camera.position.copy(s.pos);
    camera.rotation.set(s.pitch, s.yaw, 0, 'YXZ');
    const gliding = Boolean(s.target && s.pos.distanceTo(s.target.pos) > 0.01) || Boolean(s.back);
    return gliding || s.vel.lengthSq() > SETTLED || Math.abs(look.yaw - s.yaw) > SETTLED || Math.abs(look.pitch - s.pitch) > SETTLED;
  };

  const handlers = {
    pointermove: (e) => {
      const r = surface.getBoundingClientRect();
      s.pointer.x = Math.min(Math.max(((e.clientX - r.left) / r.width) * 2 - 1, -1), 1);
      s.pointer.y = Math.min(Math.max(((e.clientY - r.top) / r.height) * 2 - 1, -1), 1);
    },
  };
  const keyHandlers = {
    keydown: (e) => {
      const k = e.key.toLowerCase();
      if (!(k in KEYS) || isTyping(e)) return;
      e.preventDefault();
      if (s.target) return;
      s.keys.add(k);
    },
    keyup: (e) => s.keys.delete(e.key.toLowerCase()),
    blur: () => s.keys.clear(),
  };
  surface.addEventListener('pointermove', handlers.pointermove);
  for (const [type, fn] of Object.entries(keyHandlers)) window.addEventListener(type, fn);

  return {
    update,
    /** Teleports into a space (hall or gallery) facing `yaw`, confined to `bounds`. */
    place: (p, yaw, bounds) => {
      s.pos.set(p.x, EYE_HEIGHT, p.z);
      s.vel.set(0, 0, 0);
      s.yaw = yaw;
      s.baseYaw = yaw;
      s.bounds = bounds;
      s.target = null;
      s.back = null;
    },
    /** Glides to a viewing spot and settles the gaze on the piece (yaw, pitch). */
    approach: (p, yaw, pitch = 0) => {
      s.back ??= { pos: s.pos.clone() };
      s.target = { pos: new THREE.Vector3(p.x, p.y, p.z), yaw, pitch };
      s.vel.set(0, 0, 0);
      s.keys.clear();
    },
    /** @returns {boolean} true if there was an approach to leave */
    retreat: () => {
      if (!s.target) return false;
      s.target = null;
      return true;
    },
    isApproached: () => Boolean(s.target),
    dispose: () => {
      surface.removeEventListener('pointermove', handlers.pointermove);
      for (const [type, fn] of Object.entries(keyHandlers)) window.removeEventListener(type, fn);
    },
  };
}
