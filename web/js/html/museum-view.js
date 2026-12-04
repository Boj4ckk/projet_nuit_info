import { el, accentStyle, glyphMark } from './dom.js';
import { hrefFor } from '../router.js';
import { plural } from '../format.js';

/** @param {{id: string, label: string, range: string, summary: string}} period */
const periodItem = (period) => el('li', { class: 'period' }, [
  el('span', { class: 'period-range' }, period.range),
  el('h3', {}, period.label),
  el('p', {}, period.summary),
]);

/** @param {{slug: string, name: string, tagline: string, summary: string, accent: string, glyph: string, inventionCount: number}} room */
const roomCard = (room) => el('li', {}, el('a', { class: 'room-card', href: hrefFor('room', room.slug), style: accentStyle(room.accent) }, [
  glyphMark(room.glyph),
  el('h3', {}, room.name),
  el('p', { class: 'tagline' }, room.tagline),
  el('p', {}, room.summary),
  el('span', { class: 'count' }, `${room.inventionCount} ${plural(room.inventionCount, 'réussite')}`),
]));

/**
 * Default view and the fallback when WebGL is unavailable: must stand on its own.
 * @param {{title: string, pitch: string[], periods: Array<Object>, rooms: Array<Object>}} museum
 * @returns {HTMLElement}
 */
export function renderMuseum(museum) {
  return el('div', { class: 'museum' }, [
    el('section', { class: 'hero' }, [
      el('h1', {}, museum.title),
      ...museum.pitch.map((line) => el('p', {}, line)),
      el('a', { class: 'button', href: '#/verification' }, 'Passer au poste de vérification'),
    ]),
    el('section', { 'aria-labelledby': 'periods-title' }, [
      el('h2', { id: 'periods-title' }, 'Quatre décennies'),
      el('ol', { class: 'periods' }, museum.periods.map(periodItem)),
    ]),
    el('section', { 'aria-labelledby': 'rooms-title' }, [
      el('h2', { id: 'rooms-title' }, 'Les salles'),
      el('ul', { class: 'rooms' }, museum.rooms.map(roomCard)),
    ]),
  ]);
}
