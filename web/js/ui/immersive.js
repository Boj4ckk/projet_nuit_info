import { el } from '../html/dom.js';
import { hrefFor } from '../router.js';
import { neighbours } from '../store.js';
import { mountMuseum } from '../scene/museum-scene.js';
import { hallSpace, gallerySpace } from '../scene/spaces.js';

/**
 * Immersive first-person layer over the DOM museum, which stays the accessible fallback.
 * @param {{museum: Object, getRoom: (slug: string) => Promise<Object>, getInvention: (slug: string) => Promise<Object>,
 *   openPanel: (kind: string, data: Object, close: () => void) => HTMLElement|null, onLeave: () => void}} deps
 * @returns {{go: (route: {view: string, slug?: string}) => Promise<void>, dispose: () => void}}
 */
export function startImmersive({ museum, getRoom, getInvention, openPanel, onLeave }) {
  const host = el('div', { class: 'immersive-host' });
  document.body.append(host);
  document.body.classList.add('immersive');
  let current = '';
  let panelClose = null;

  const closePanel = () => {
    panelClose?.();
    panelClose = null;
    scene.ui.panel.replaceChildren();
    scene.retreat();
    scene.ui.canvas.focus();
  };

  const showPanel = (kind, data) => {
    const node = openPanel(kind, data, closePanel);
    if (!node) return;
    scene.ui.panel.replaceChildren(node);
    panelClose = node.onClose ?? null;
    // Next frame, so the reveal transition plays from its off-screen start.
    requestAnimationFrame(() => {
      node.classList.add('open');
      node.querySelector('.cartel-close').focus({ preventScroll: true });
    });
  };

  const scene = mountMuseum(host, {
    onActivate: (data, approach) => {
      if (data.kind === 'room') {
        location.hash = hrefFor('room', data.slug);
        return;
      }
      approach();
      showPanel(data.kind, data);
    },
    onBack: () => closePanel(),
  });

  scene.ui.actions.append(
    el('a', { class: 'hud-button', href: '#/' }, 'Hall'),
    el('button', { class: 'hud-button', type: 'button', onclick: onLeave }, 'Visite texte'),
  );

  const onEscape = (e) => {
    if (e.key !== 'Escape') return;
    if (scene.ui.panel.childElementCount) closePanel();
    else scene.retreat();
  };
  window.addEventListener('keydown', onEscape);

  const enterHall = () => {
    if (current === 'hall') return;
    current = 'hall';
    scene.enter((mats) => hallSpace(museum, mats), { title: museum.title });
  };

  const enterRoom = async (slug) => {
    if (current === `room:${slug}`) return;
    const room = await getRoom(slug);
    const { next } = neighbours(museum.rooms, (r) => r.slug === slug);
    current = `room:${slug}`;
    scene.enter((mats) => gallerySpace(room, museum.periods, mats, { next }), { title: `${room.glyph} ${room.name}`, periods: museum.periods });
  };

  const routes = {
    room: ({ slug }) => enterRoom(slug),
    invention: async ({ slug }) => {
      const inv = await getInvention(slug);
      await enterRoom(inv.roomSlug);
      scene.focus(slug);
      showPanel('piece', { slug });
    },
    guardian: () => {
      enterHall();
      showPanel('guardian', {});
    },
  };

  return {
    go: async (route) => {
      scene.ui.panel.replaceChildren();
      panelClose?.();
      panelClose = null;
      await (routes[route.view] ?? enterHall)(route);
    },
    dispose: () => {
      panelClose?.();
      window.removeEventListener('keydown', onEscape);
      scene.dispose();
      host.remove();
      document.body.classList.remove('immersive');
    },
  };
}
