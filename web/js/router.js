// Hash routing: the backend negotiates text vs HTML on real paths (/salles, /registre…),
// so client-side routes must never collide with them.

/** @typedef {{view: 'museum'|'room'|'invention'|'registry'|'guardian'|'not-found', slug?: string}} Route */

const STATIC_ROUTES = { '': 'museum', registre: 'registry', verification: 'guardian' };
const SLUG_ROUTES = { salle: 'room', invention: 'invention' };

/**
 * @param {string} hash location.hash, e.g. "#/salle/sante-vivant"
 * @returns {Route}
 */
export function parseRoute(hash) {
  const [head = '', slug, ...rest] = hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  if (rest.length > 0) return { view: 'not-found' };
  if (slug === undefined && head in STATIC_ROUTES) return { view: STATIC_ROUTES[head] };
  if (slug !== undefined && head in SLUG_ROUTES) return { view: SLUG_ROUTES[head], slug: decodeURIComponent(slug) };
  return { view: 'not-found' };
}

/** @param {'room'|'invention'} view @param {string} slug */
export const hrefFor = (view, slug) => `#/${view === 'room' ? 'salle' : 'invention'}/${encodeURIComponent(slug)}`;
