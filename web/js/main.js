import { installErrorCapture, keep, notify } from './errors.js';
import { parseRoute } from './router.js';
import { museum, visitorAlias, hasVoted, markVoted, sceneEnabled, setSceneEnabled, webglAvailable } from './store.js';
import { el } from './html/dom.js';
import { renderMuseum } from './html/museum-view.js';
import { renderRoom } from './html/room-view.js';
import { renderInvention } from './html/invention-view.js';
import { renderRegistry } from './html/registry-view.js';
import { renderGuardian } from './ui/guardian.js';
import { cartel, panel } from './ui/cartel.js';
import { getRoom, getInvention, getRegistry, vote, startGuardian, answerGuardian, abandonGuardian } from './api.js';

/** @param {string} slug */
async function castVote(slug) {
  const res = await vote(slug, visitorAlias());
  markVoted(slug);
  return res;
}

/** Each view resolves to a DOM node and a document title; errors bubble to render(). */
const VIEWS = {
  museum: async () => {
    const m = await museum();
    return { node: renderMuseum(m), title: m.title };
  },
  room: async ({ slug }) => {
    const [m, room] = await Promise.all([museum(), getRoom(slug)]);
    return { node: renderRoom(room, m), title: room.name };
  },
  invention: async ({ slug }) => {
    const [m, inv] = await Promise.all([museum(), getInvention(slug)]);
    const room = await getRoom(inv.roomSlug);
    const voting = { alreadyVoted: hasVoted(slug), onVote: castVote };
    return { node: renderInvention(inv, m, room, voting), title: inv.name };
  },
  registry: async () => ({ node: renderRegistry(await getRegistry()), title: 'Registre' }),
  guardian: async () => ({
    ...renderGuardian({ start: startGuardian, answer: answerGuardian, abandon: abandonGuardian }),
    title: 'Poste de vérification',
  }),
};

const notFound = () => ({
  node: el('div', { class: 'state' }, [el('h1', {}, 'Cette pièce n’est pas exposée'), el('p', {}, el('a', { href: '#/' }, "Revenir à l'entrée du musée"))]),
  title: 'Introuvable',
});

/** @param {Error & {status?: number}} error a 404 is a wrong link, not an outage: no retry button */
const failure = (error) => (error.status === 404 ? notFound() : {
  node: el('div', { class: 'state', role: 'alert' }, [
    el('h1', {}, 'Cette salle ne répond pas'),
    el('p', {}, error.message),
    el('button', { class: 'button', type: 'button', onclick: () => render() }, 'Réessayer'),
  ]),
  title: 'Erreur',
});

/** @param {string} view */
function markCurrentNav(view) {
  for (const a of document.querySelectorAll('.site-header nav a')) {
    if (parseRoute(a.getAttribute('href')).view === view) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
}

let renderToken = 0;
/** Cleanup of the view on screen (guardian session, WebGL context): run before the next one mounts. */
let disposeCurrent = () => {};

async function render() {
  const token = ++renderToken;
  const route = parseRoute(location.hash);
  const view = VIEWS[route.view];
  const main = document.getElementById('view');
  markCurrentNav(route.view);
  main.setAttribute('aria-busy', 'true');
  const result = view ? await view(route).catch(failure) : notFound();
  // A slower earlier navigation must not overwrite the page the visitor is now on.
  if (token !== renderToken) {
    result.dispose?.();
    return;
  }
  disposeCurrent();
  disposeCurrent = result.dispose ?? (() => {});
  main.replaceChildren(result.node);
  main.removeAttribute('aria-busy');
  document.title = `${result.title} · Musée des Réussites`;
  // Moves screen readers and keyboard users to the new content, as a full page load would.
  if (route.view !== 'museum' || location.hash) main.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  syncImmersive(route);
}

/** @type {{go: Function, dispose: Function}|null} */
let immersive = null;

/**
 * Panels opened from the 3D scene: the cartel of a piece, or the guardian's interrogation.
 * @param {'piece'|'guardian'} kind
 * @param {{slug?: string}} data
 * @param {() => void} close
 * @returns {HTMLElement|null}
 */
function openPanel(kind, data, close) {
  if (kind === 'piece') return cartel(getInvention(data.slug), { alreadyVoted: hasVoted, onVote: castVote }, close);
  if (kind !== 'guardian') return null;
  const guardian = renderGuardian({ start: startGuardian, answer: answerGuardian, abandon: abandonGuardian });
  const node = panel('guardian-title', close, [guardian.node]);
  node.classList.add('wide');
  // Closing the panel abandons an open session: the visitor can leave at any time (DelwrApp).
  node.onClose = guardian.dispose;
  return node;
}

function leaveImmersive() {
  setSceneEnabled(false);
  immersive?.dispose();
  immersive = null;
  syncModeButton();
  document.getElementById('view').focus();
}

/**
 * The DOM museum is always rendered first; the 3D layer mounts over it when allowed.
 * Any failure (CDN, WebGL) leaves the DOM museum in place.
 * @param {{view: string, slug?: string}} route
 */
async function syncImmersive(route) {
  if (!sceneEnabled()) return;
  try {
    if (!immersive) {
      const [{ startImmersive }, m] = await Promise.all([import('./ui/immersive.js'), museum()]);
      immersive ??= startImmersive({ museum: m, getRoom, getInvention, openPanel, onLeave: leaveImmersive });
    }
    await immersive.go(route);
  } catch (e) {
    keep(String(e?.message ?? e), 'scene');
    immersive?.dispose();
    immersive = null;
    notify('La visite en 3D est indisponible sur cet appareil. Le musée reste entièrement visitable ici.');
  }
}

function syncModeButton() {
  const button = document.getElementById('mode-toggle');
  button.hidden = !webglAvailable() || sceneEnabled();
}

/** Entry back into the 3D visit from the DOM museum; the choice is remembered. */
function installModeToggle() {
  const button = document.getElementById('mode-toggle');
  button.addEventListener('click', () => {
    setSceneEnabled(true);
    syncModeButton();
    syncImmersive(parseRoute(location.hash));
  });
  syncModeButton();
}

installErrorCapture();
installModeToggle();
window.addEventListener('hashchange', render);
render();
