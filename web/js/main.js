import { installErrorCapture } from './errors.js';
import { parseRoute } from './router.js';
import { museum } from './store.js';
import { el } from './html/dom.js';
import { renderMuseum } from './html/museum-view.js';

/** Each view resolves to a DOM node and a document title; errors bubble to render(). */
const VIEWS = {
  museum: async () => {
    const m = await museum();
    return { node: renderMuseum(m), title: m.title };
  },
};

const notFound = () => ({
  node: el('div', { class: 'state' }, [el('h1', {}, 'Salle introuvable'), el('p', {}, el('a', { href: '#/' }, "Revenir à l'entrée du musée"))]),
  title: 'Introuvable',
});

/** @param {Error} error */
const failure = (error) => ({
  node: el('div', { class: 'state', role: 'alert' }, [
    el('h1', {}, 'Cette salle ne répond pas'),
    el('p', {}, error.message),
    el('button', { class: 'button', type: 'button', onclick: () => render() }, 'Réessayer'),
  ]),
  title: 'Erreur',
});

let renderToken = 0;

async function render() {
  const token = ++renderToken;
  const route = parseRoute(location.hash);
  const view = VIEWS[route.view];
  const main = document.getElementById('view');
  main.setAttribute('aria-busy', 'true');
  const result = view ? await view(route).catch(failure) : notFound();
  // A slower earlier navigation must not overwrite the page the visitor is now on.
  if (token !== renderToken) return;
  main.replaceChildren(result.node);
  main.removeAttribute('aria-busy');
  document.title = `${result.title} · Musée des Réussites`;
  // Moves screen readers and keyboard users to the new content, as a full page load would.
  if (route.view !== 'museum' || location.hash) main.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

installErrorCapture();
window.addEventListener('hashchange', render);
render();
