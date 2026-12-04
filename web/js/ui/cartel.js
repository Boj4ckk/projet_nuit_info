import { el } from '../html/dom.js';
import { voteBlock } from '../html/vote.js';

/**
 * Panel shell shared by the cartel and the guardian: a dialog over the scene, closed by its button or Escape.
 * @param {string} titleId id of the heading that names the dialog
 * @param {() => void} close
 * @param {Array<Node>} children
 * @returns {HTMLElement}
 */
export function panel(titleId, close, children) {
  return el('aside', { class: 'cartel', role: 'dialog', 'aria-labelledby': titleId }, [
    el('button', { class: 'cartel-close', type: 'button', onclick: close, 'aria-label': 'Fermer et reculer' }, '×'),
    ...children,
  ]);
}

/**
 * Museum label of one piece, opened when the visitor walks up to it. Content comes from the API only.
 * @param {Promise<{slug: string, name: string, year: number, inventors: string, story: string, impact: string, votes: number}>} loading
 * @param {{alreadyVoted: (slug: string) => boolean, onVote: (slug: string) => Promise<{votes: number}>}} voting
 * @param {() => void} close
 * @returns {HTMLElement}
 */
export function cartel(loading, voting, close) {
  const body = el('div', { class: 'cartel-body' }, el('p', { class: 'muted' }, 'Lecture du cartel…'));
  const node = panel('cartel-title', close, [body]);
  loading.then((inv) => {
    body.replaceChildren(
      el('p', { class: 'cartel-year' }, String(inv.year)),
      el('h2', { id: 'cartel-title' }, inv.name),
      el('p', { class: 'cartel-inventors' }, inv.inventors),
      el('p', {}, inv.story),
      el('h3', {}, 'Ce que cela a changé'),
      el('p', {}, inv.impact),
      voteBlock(inv, { alreadyVoted: voting.alreadyVoted(inv.slug), onVote: voting.onVote }),
    );
  }).catch((e) => body.replaceChildren(el('p', { role: 'alert' }, `Cartel illisible : ${e.message}`)));
  return node;
}
