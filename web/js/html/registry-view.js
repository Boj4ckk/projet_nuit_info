import { el } from './dom.js';
import { verdictTitle, formatDate, plural } from '../format.js';

/** @param {string} label @param {number} n @param {string} kind */
const tally = (label, n, kind) => el('div', { class: `tally ${kind}` }, [el('span', { class: 'tally-n' }, String(n)), el('span', {}, label)]);

/** @param {{alias: string, verdict: 'human'|'machine'|'uncertain', confidence: number, at: string}} e */
const entryRow = (e) => el('tr', {}, [
  el('th', { scope: 'row' }, e.alias),
  el('td', {}, el('span', { class: `verdict-tag ${e.verdict}` }, verdictTitle(e.verdict))),
  el('td', { class: 'num' }, `${Math.round(e.confidence * 100)} %`),
  el('td', {}, el('time', { datetime: e.at }, formatDate(e.at))),
]);

/**
 * Shared state changed by the guardian: what Othila's jury checks from both web and terminal.
 * @param {{humans: number, machines: number, entries: Array<Object>}} registry
 * @returns {HTMLElement}
 */
export function renderRegistry(registry) {
  const n = registry.entries.length;
  return el('div', { class: 'registry' }, [
    el('header', { class: 'page-head' }, [
      el('h1', {}, 'Le registre des visiteurs'),
      el('p', { class: 'lede' }, 'Chaque signature passe par le poste de vérification. Le conservateur y consigne qui, selon lui, est humain.'),
    ]),
    el('div', { class: 'tallies' }, [
      tally(plural(registry.humans, 'humain'), registry.humans, 'human'),
      tally(plural(registry.machines, 'machine'), registry.machines, 'machine'),
      tally(plural(n, 'signature'), n, 'total'),
    ]),
    n
      ? el('table', { class: 'entries' }, [
        el('caption', { class: 'visually-hidden' }, 'Signatures du registre, la plus récente en premier'),
        el('thead', {}, el('tr', {}, ['Visiteur', 'Verdict', 'Confiance', 'Date'].map((h) => el('th', { scope: 'col' }, h)))),
        el('tbody', {}, registry.entries.map(entryRow)),
      ])
      : el('p', { class: 'empty' }, "Personne n'a encore signé."),
    el('p', {}, el('a', { class: 'button', href: '#/verification' }, 'Signer à votre tour')),
  ]);
}
