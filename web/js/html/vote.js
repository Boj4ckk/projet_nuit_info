import { el } from './dom.js';
import { plural } from '../format.js';

/** @param {number} n */
export const votesLabel = (n) => `${n} ${plural(n, 'visiteur')} ${plural(n, 'admire', 'admirent')} cette réussite`;

const VOTED_TEXT = 'Votre admiration est consignée';

/**
 * The state-changing action graded by Othila: shared by the DOM sheet and the 3D cartel.
 * @param {{slug: string, votes: number}} inv
 * @param {{alreadyVoted: boolean, onVote: (slug: string) => Promise<{votes: number}>}} voting
 * @returns {HTMLElement}
 */
export function voteBlock(inv, { alreadyVoted, onVote }) {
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
