import { el, breadcrumb, accentStyle, glyphMark, pager } from './dom.js';
import { hrefFor } from '../router.js';
import { periodById, neighbours } from '../store.js';

/** @param {{slug: string, name: string, year: number, teaser: string}} inv */
const inventionItem = (inv) => el('li', { class: 'tl-item' }, [
  el('span', { class: 'tl-year' }, String(inv.year)),
  el('div', {}, [
    el('h4', {}, el('a', { href: hrefFor('invention', inv.slug) }, inv.name)),
    el('p', {}, inv.teaser),
  ]),
]);

/**
 * @param {{period: string, inventions: Array<Object>}} segment
 * @param {Array<{id: string, label: string, range: string}>} periods
 */
function periodSegment(segment, periods) {
  const period = periodById(periods, segment.period) ?? { label: segment.period, range: '' };
  const titleId = `period-${segment.period}`;
  return el('section', { class: 'tl-period', 'aria-labelledby': titleId }, [
    el('header', {}, [el('span', { class: 'period-range' }, period.range), el('h3', { id: titleId }, period.label)]),
    segment.inventions.length
      ? el('ol', { class: 'tl-list' }, segment.inventions.map(inventionItem))
      : el('p', { class: 'muted' }, 'Aucune pièce exposée pour cette période.'),
  ]);
}

/**
 * Timeline arrives already grouped by period from the API: no regrouping client-side (domain logic).
 * @param {{name: string, tagline: string, summary: string, accent: string, glyph: string, timeline: Array<Object>}} room
 * @param {{periods: Array<Object>, rooms: Array<{slug: string, name: string}>}} museum
 * @returns {HTMLElement}
 */
export function renderRoom(room, museum) {
  const { prev, next } = neighbours(museum.rooms, (r) => r.slug === room.slug);
  const link = (r) => r && { href: hrefFor('room', r.slug), label: r.name };
  return el('article', { class: 'room', style: accentStyle(room.accent) }, [
    breadcrumb([{ label: 'Musée', href: '#/' }, { label: room.name }]),
    el('header', { class: 'room-head' }, [
      glyphMark(room.glyph),
      el('h1', {}, room.name),
      el('p', { class: 'tagline' }, room.tagline),
      el('p', { class: 'lede' }, room.summary),
    ]),
    el('h2', { class: 'visually-hidden' }, 'Parcours chronologique'),
    el('div', { class: 'timeline' }, room.timeline.map((seg) => periodSegment(seg, museum.periods))),
    pager('Autres salles', link(prev), link(next)),
  ]);
}
