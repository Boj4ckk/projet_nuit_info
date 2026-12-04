// Local capture only: POST /api/client-errors is a pending contract amendment, not yet approved.

const MAX_KEPT = 50;

/** @type {Array<{message: string, source: string, at: string}>} */
export const captured = [];

// Toggled with localStorage.debug = '1' instead of leaving console.log in code (Sonar flags it).
const debugEnabled = () => globalThis.localStorage?.getItem('debug') === '1';

/** @param {...any} args */
export function debug(...args) {
  if (debugEnabled()) console.debug('[musee]', ...args);
}

/**
 * Keeps the most recent errors in memory, bounded so a looping error cannot grow it forever.
 * @param {string} message
 * @param {string} source
 */
export function keep(message, source) {
  captured.push({ message, source, at: new Date().toISOString() });
  if (captured.length > MAX_KEPT) captured.shift();
  debug(source, message);
}

/** @param {string} text */
export function notify(text) {
  document.getElementById('notice').textContent = text;
}

export function installErrorCapture() {
  window.addEventListener('error', (e) => {
    keep(e.message, `${e.filename}:${e.lineno}:${e.colno}`);
    notify('Un incident est survenu sur cette page. Le musée reste visitable.');
  });
  window.addEventListener('unhandledrejection', (e) => {
    keep(String(e.reason?.message ?? e.reason), 'promise');
  });
}
