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

/** @param {Array<{id: string}>} periods @param {string} id */
export const periodById = (periods, id) => periods.find((p) => p.id === id);
