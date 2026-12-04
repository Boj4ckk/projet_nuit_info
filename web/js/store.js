import { getMuseum } from './api.js';

const ALIAS_KEY = 'musee.alias';

/** @type {Promise<any>|null} */
let museumPromise = null;

/** Museum overview is static for the night: fetched once, shared by every view. */
export function museum() {
  museumPromise ??= getMuseum().catch((e) => {
    museumPromise = null;
    throw e;
  });
  return museumPromise;
}

/**
 * Stable per-browser alias: the backend makes votes idempotent per alias, so one visitor = one vote.
 * @returns {string}
 */
export function visitorAlias() {
  let alias = localStorage.getItem(ALIAS_KEY);
  if (!alias) {
    alias = `visiteur-${crypto.randomUUID().slice(0, 8)}`;
    localStorage.setItem(ALIAS_KEY, alias);
  }
  return alias;
}

const VOTED_KEY = 'musee.voted';

const readVoted = () => new Set(JSON.parse(localStorage.getItem(VOTED_KEY) ?? '[]'));

/** UI hint only: the backend is the source of truth and already ignores repeat votes per alias. */
export const hasVoted = (slug) => readVoted().has(slug);

/** @param {string} slug */
export function markVoted(slug) {
  const voted = readVoted().add(slug);
  localStorage.setItem(VOTED_KEY, JSON.stringify([...voted]));
}

/**
 * @template T
 * @param {T[]} list
 * @param {(item: T) => boolean} isCurrent
 * @returns {{prev?: T, next?: T}}
 */
export function neighbours(list, isCurrent) {
  const i = list.findIndex(isCurrent);
  return i < 0 ? {} : { prev: list[i - 1], next: list[i + 1] };
}

const MODE_KEY = 'musee.mode';

export const prefersReducedMotion = () => globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

/** Probed once: creating WebGL contexts is costly and browsers cap how many may live at once. */
let webgl;
export function webglAvailable() {
  webgl ??= Boolean(document.createElement('canvas').getContext('webgl2'));
  return webgl;
}

/** 3D by default when WebGL works, except under prefers-reduced-motion; the visitor's choice wins. */
export function sceneEnabled() {
  const choice = localStorage.getItem(MODE_KEY);
  if (choice === 'html') return false;
  return webglAvailable() && (choice === '3d' || !prefersReducedMotion());
}

/** @param {boolean} on */
export const setSceneEnabled = (on) => localStorage.setItem(MODE_KEY, on ? '3d' : 'html');

/** @param {Array<{id: string}>} periods @param {string} id */
export const periodById = (periods, id) => periods.find((p) => p.id === id);
