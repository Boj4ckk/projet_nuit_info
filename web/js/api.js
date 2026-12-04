// The only module that knows backend URLs: views receive data, never fetch.

// Matches Othila's 10 s per-request budget; the backend already caps the LLM at 6 s.
const REQUEST_TIMEOUT_MS = 10000;

export class ApiError extends Error {
  /**
   * @param {string} code
   * @param {string} message
   * @param {number} status
   */
  constructor(code, message, status) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

/**
 * @param {string} path
 * @param {Object} [body] JSON body; presence switches the method to POST
 * @returns {Promise<any>}
 */
async function request(path, body) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), REQUEST_TIMEOUT_MS);
  // Explicit JSON Accept: the backend negotiates text vs HTML on the same URLs.
  const init = { headers: { Accept: 'application/json' }, signal: ctrl.signal };
  if (body !== undefined) {
    init.method = 'POST';
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  try {
    const res = await fetch(path, init);
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const err = data?.error ?? {};
      throw new ApiError(err.code ?? 'http_error', err.message ?? `Erreur ${res.status}`, res.status);
    }
    if (data === null) throw new ApiError('bad_payload', 'Réponse illisible du serveur.', res.status);
    return data;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    const timedOut = e.name === 'AbortError';
    throw new ApiError(timedOut ? 'timeout' : 'network', timedOut ? 'Le serveur met trop de temps à répondre.' : 'Serveur injoignable.', 0);
  } finally {
    clearTimeout(timer);
  }
}

/** @type {Map<string, Promise<any>>} */
const inFlight = new Map();

/**
 * Shares one in-flight GET between callers: the DOM view, the 3D layer and the cartel ask for the
 * same resource at once, and duplicate requests were seen stalling. Never caches a settled answer,
 * so vote counts stay fresh.
 * @param {string} path
 */
function get(path) {
  if (!inFlight.has(path)) inFlight.set(path, request(path).finally(() => inFlight.delete(path)));
  return inFlight.get(path);
}

const enc = encodeURIComponent;

export const getMuseum = () => get('/api/museum');
/** @param {string} slug */
export const getRoom = (slug) => get(`/api/rooms/${enc(slug)}`);
/** @param {string} slug */
export const getInvention = (slug) => get(`/api/inventions/${enc(slug)}`);
export const getRegistry = () => get('/api/registry');
/** @param {string} slug @param {string} alias */
export const vote = (slug, alias) => request(`/api/inventions/${enc(slug)}/vote`, { alias });
export const startGuardian = () => request('/api/guardian/sessions', {});
/** @param {string} id @param {string} answer */
export const answerGuardian = (id, answer) => request(`/api/guardian/sessions/${enc(id)}/answers`, { answer });
/** @param {string} id */
export const abandonGuardian = (id) => request(`/api/guardian/sessions/${enc(id)}/abandon`, {});
