import { el, breadcrumb, accentStyle, pager } from './dom.js';
import { hrefFor } from '../router.js';
import { periodById, neighbours } from '../store.js';
import { plural } from '../format.js';

/** @param {number} n */
export const votesLabel = (n) => `${n} ${plural(n, 'visiteur')} ${plural(n, 'admire', 'admirent')} cette réussite`;

const VOTED_TEXT = 'Votre admiration est consignée';

/**
 * @param {{slug: string, votes: number}} inv
 * @param {{alreadyVoted: boolean, onVote: (slug: string) => Promise<{votes: number}>}} voting
 */
function voteBlock(inv, { alreadyVoted, onVote }) {
  const count = el('p', { class: 'vote-count', 'aria-live': 'polite' }, votesLabel(inv.votes));
  const button = el('button', { class: 'button', type: 'button', disabled: alreadyVoted }, alreadyVoted ? VOTED_TEXT : "J'admire cette réussite");
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const res = await onVote(inv.slug);
      count.textContent = votesLabel(res.votes);
      button.textContent = VOTED_TEXT;
    } catch (e) {
      count.textContent = `Vote non enregistré : ${e.message}`;
      button.disabled = false;
    }
  });
  return el('div', { class: 'vote' }, [button, count]);
}

/**
 * @param {{slug: string, name: string, year: number, period: string, inventors: string, roomSlug: string, story: string, impact: string, votes: number}} inv
 * @param {{periods: Array<Object>, rooms: Array<{slug: string, name: string, accent: string}>}} museum
 * @param {{timeline: Array<{inventions: Array<{slug: string, name: string}>}>}} room the invention's room, for corridor navigation
 * @param {{alreadyVoted: boolean, onVote: (slug: string) => Promise<{votes: number}>}} voting
 * @returns {HTMLElement}
 */
export function renderInvention(inv, museum, room, voting) {
  const roomInfo = museum.rooms.find((r) => r.slug === inv.roomSlug);
  const period = periodById(museum.periods, inv.period);
  // Flattening keeps the API's chronological order: walking the corridor piece by piece.
  const { prev, next } = neighbours(room.timeline.flatMap((seg) => seg.inventions), (i) => i.slug === inv.slug);
  const link = (i) => i && { href: hrefFor('invention', i.slug), label: i.name };
  return el('article', { class: 'invention', style: roomInfo && accentStyle(roomInfo.accent) }, [
    breadcrumb([
      { label: 'Musée', href: '#/' },
      { label: roomInfo?.name ?? inv.roomSlug, href: hrefFor('room', inv.roomSlug) },
      { label: inv.name },
    ]),
    el('header', { class: 'inv-head' }, [
      el('p', { class: 'inv-year' }, String(inv.year)),
      el('h1', {}, inv.name),
      el('p', { class: 'inv-meta' }, [period ? `${period.label} · ${period.range}` : inv.period, el('br'), inv.inventors]),
    ]),
    el('div', { class: 'inv-body' }, [
      el('section', { 'aria-labelledby': 'story-title' }, [el('h2', { id: 'story-title' }, "L'histoire"), el('p', {}, inv.story)]),
      el('section', { 'aria-labelledby': 'impact-title' }, [el('h2', { id: 'impact-title' }, 'Ce que cela a changé'), el('p', {}, inv.impact)]),
    ]),
    voteBlock(inv, voting),
    pager('Pièces voisines dans cette salle', link(prev), link(next)),
  ]);
}
