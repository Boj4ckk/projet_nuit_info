// Every string goes through text nodes, never innerHTML: content comes from the API and from
// visitors' guardian answers, so it must not be able to inject markup.

/**
 * @param {string} tag
 * @param {Object<string, any>} [props] attributes; `class` sets className, `on<event>` adds a listener
 * @param {Array<Node|string|null|undefined|false>|Node|string} [children]
 * @returns {HTMLElement}
 */
export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  node.append(...[children].flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/**
 * @param {Array<{label: string, href?: string}>} items last item is the current page
 * @returns {HTMLElement}
 */
export function breadcrumb(items) {
  const last = items.length - 1;
  return el('nav', { class: 'crumbs', 'aria-label': "Fil d'Ariane" }, el('ol', {}, items.map((it, i) =>
    el('li', {}, i === last ? el('span', { 'aria-current': 'page' }, it.label) : el('a', { href: it.href }, it.label)))));
}

/**
 * Accent is an identity colour, never a text colour: exposed as a CSS variable for borders and glyphs only.
 * @param {string} accent
 */
export const accentStyle = (accent) => `--accent:${accent}`;

/**
 * Previous/next links; a missing side keeps its slot so the other stays aligned.
 * @param {string} label accessible name of the navigation
 * @param {{href: string, label: string}} [prev]
 * @param {{href: string, label: string}} [next]
 */
export const pager = (label, prev, next) => el('nav', { class: 'pager', 'aria-label': label }, [
  prev ? el('a', { href: prev.href, rel: 'prev' }, [el('span', {}, 'Précédent'), prev.label]) : el('span'),
  next ? el('a', { href: next.href, rel: 'next' }, [el('span', {}, 'Suivant'), next.label]) : el('span'),
]);

/** @param {string} glyph decorative, the room name carries the meaning */
export const glyphMark = (glyph) => el('span', { class: 'glyph', 'aria-hidden': 'true' }, glyph);
