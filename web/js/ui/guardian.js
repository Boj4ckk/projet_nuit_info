import { el } from '../html/dom.js';
import { verdictTitle, confidenceText, signalLean, formatWeight } from '../format.js';

// Backend cuts the LLM at 6 s then falls back to its heuristic: the wait UI mirrors that cap
// so the visitor never reads a stall as a crash.
const LLM_CAP_MS = 6000;
// Mirrors GuardianAnswerIn.max_length in the frozen contract.
const ANSWER_MAX = 2000;

const LEAN_TEXT = { human: 'penche humain', machine: 'penche machine', neutral: 'sans effet' };

/** @param {'guardian'|'visitor'} who @param {string} text @param {string} [extra] */
const bubble = (who, text, extra = '') => el('li', { class: `msg ${who} ${extra}`.trim() }, [
  el('span', { class: 'visually-hidden' }, who === 'guardian' ? 'Le gardien : ' : 'Vous : '),
  text,
]);

/** Typing indicator whose wording changes once the LLM cap is passed. */
function waitingBubble() {
  const label = el('span', {}, 'Le gardien examine votre réponse');
  const node = el('li', { class: 'msg guardian waiting' }, [
    el('span', { class: 'dots', 'aria-hidden': 'true' }, [el('i'), el('i'), el('i')]),
    label,
    el('span', { class: 'cap', 'aria-hidden': 'true', style: `--cap:${LLM_CAP_MS}ms` }),
  ]);
  const timer = setTimeout(() => { label.textContent = 'Il ressort ses grilles manuscrites, encore un instant'; }, LLM_CAP_MS);
  return { node, stop: () => { clearTimeout(timer); node.remove(); } };
}

/** @param {{name: string, weight: number, note: string}} s */
function signalItem(s) {
  const lean = signalLean(s.weight);
  return el('li', { class: `signal ${lean}` }, [
    el('span', { class: 'signal-weight' }, formatWeight(s.weight)),
    el('span', { class: 'signal-body' }, [el('strong', {}, s.name), ` · ${LEAN_TEXT[lean]}`, el('br'), s.note]),
  ]);
}

/**
 * Weighted clues first, by strength; neutral ones folded away but still disclosed.
 * @param {Array<{name: string, weight: number, note: string}>} signals
 */
function signalsList(signals) {
  const byStrength = [...signals].sort((a, b) => Math.abs(b.weight) - Math.abs(a.weight));
  const weighted = byStrength.filter((s) => s.weight !== 0);
  const neutral = byStrength.filter((s) => s.weight === 0);
  return el('div', { class: 'signals' }, [
    el('h3', {}, 'Les indices retenus'),
    weighted.length ? el('ul', {}, weighted.map(signalItem)) : el('p', { class: 'muted' }, 'Aucun indice ne penche nettement.'),
    neutral.length > 0 && el('details', {}, [
      el('summary', {}, `Indices examinés sans effet (${neutral.length})`),
      el('ul', {}, neutral.map(signalItem)),
    ]),
  ]);
}

/** @param {Array<[string, string|(() => void)]>} links [label, href | click handler]; first is primary */
const actions = (links) => el('div', { class: 'actions' }, links.map(([label, target], i) => {
  const cls = i === 0 ? 'button' : 'button ghost';
  return typeof target === 'string'
    ? el('a', { class: cls, href: target }, label)
    : el('button', { class: cls, type: 'button', onclick: target }, label);
}));

/**
 * @param {{label: 'human'|'machine'|'uncertain', confidence: number, reasoning: string, signals: Array<Object>}} verdict
 * @param {() => void} restart
 */
const verdictCard = (verdict, restart) => el('section', { class: `verdict ${verdict.label}`, 'aria-labelledby': 'verdict-title', tabindex: '-1' }, [
  el('p', { class: 'verdict-kicker' }, 'Verdict du conservateur'),
  el('h2', { id: 'verdict-title' }, verdictTitle(verdict.label)),
  el('p', { class: 'verdict-confidence' }, confidenceText(verdict.confidence)),
  el('p', { class: 'verdict-reasoning' }, verdict.reasoning),
  signalsList(verdict.signals),
  actions([['Voir le registre', '#/registre'], ['Recommencer', restart]]),
]);

/** @param {string} title @param {string} text @param {() => void} restart */
const endedCard = (title, text, restart) => el('section', { class: 'ended', tabindex: '-1' }, [
  el('h2', {}, title),
  el('p', {}, text),
  actions([['Retourner au musée', '#/'], ['Recommencer', restart]]),
]);

/** @param {() => void} start */
const intro = (start) => el('section', { class: 'guardian-intro' }, [
  el('p', {}, 'En 2046, les archives du musée ont été noyées de contributions écrites par des machines. Avant de signer le registre, le conservateur vous pose quelques questions.'),
  el('ul', { class: 'rules' }, [
    el('li', {}, 'Six questions, une réponse libre à chaque fois.'),
    el('li', {}, 'Vous pouvez quitter à tout moment, rien ne sera consigné.'),
    el('li', {}, 'Vous pouvez aussi faire répondre une IA à votre place. Il le saura peut-être.'),
  ]),
  el('button', { class: 'button', type: 'button', onclick: start }, "Commencer l'interrogatoire"),
]);

/** Builds the conversation screen; behaviour is wired by the caller. */
function interrogationView() {
  const ui = {
    progressText: el('span', { class: 'progress-text' }),
    bar: el('progress', { max: '1', value: '0', 'aria-hidden': 'true' }),
    log: el('ol', { class: 'chat', 'aria-live': 'polite', 'aria-label': "Fil de l'interrogatoire" }),
    error: el('p', { class: 'form-error', role: 'alert' }),
    field: el('textarea', { id: 'answer', name: 'answer', rows: '3', maxlength: String(ANSWER_MAX), required: true, autocomplete: 'off' }),
    send: el('button', { class: 'button', type: 'submit' }, 'Répondre'),
    quit: el('button', { class: 'button ghost', type: 'button' }, "Quitter l'interrogatoire"),
  };
  ui.form = el('form', { class: 'answer-form' }, [
    el('label', { for: 'answer' }, 'Votre réponse'), ui.field, ui.error,
    el('div', { class: 'actions' }, [ui.send, ui.quit]),
  ]);
  ui.root = el('div', { class: 'interrogation' }, [el('div', { class: 'progress' }, [ui.progressText, ui.bar]), ui.log, ui.form]);
  return ui;
}

const setProgress = (ui, step, total) => {
  ui.progressText.textContent = `Question ${step} sur ${total}`;
  ui.bar.max = total;
  ui.bar.value = step;
};

const setBusy = (ui, busy) => {
  ui.field.disabled = busy;
  ui.send.disabled = busy;
};

/** @param {Object} ui @param {{reply: string, step: number, total: number, question?: string, verdict?: Object}} res @param {Object} ctx */
function applyReply(ui, res, ctx) {
  ui.log.append(bubble('guardian', res.reply, 'reply'));
  if (!res.verdict) {
    setProgress(ui, res.step, res.total);
    ui.log.append(bubble('guardian', res.question, 'question'));
    setBusy(ui, false);
    ui.field.focus();
    return;
  }
  ctx.session.id = null;
  ui.form.remove();
  setProgress(ui, res.total, res.total);
  const card = verdictCard(res.verdict, ctx.restart);
  ui.root.append(card);
  card.focus();
}

/** @param {Object} ui @param {Error & {status?: number}} err @param {string} text @param {Object} ctx */
function applyFailure(ui, err, text, ctx) {
  if (err.status === 404) {
    ctx.session.id = null;
    ctx.show(endedCard('Session expirée', 'Le gardien a perdu le fil de cette conversation. Vous pouvez en commencer une autre.', ctx.restart));
    return;
  }
  // Give the answer back so a transient failure never costs the visitor their text.
  ui.log.lastElementChild?.remove();
  ui.field.value = text;
  ui.error.textContent = `Réponse non transmise : ${err.message} Vous pouvez réessayer.`;
  setBusy(ui, false);
  ui.field.focus();
}

/** @param {Object} ui @param {Object} ctx */
async function submitAnswer(ui, ctx) {
  const text = ui.field.value.trim();
  if (!text) {
    ui.error.textContent = 'Le gardien attend une réponse, même courte.';
    return;
  }
  ui.error.textContent = '';
  ui.log.append(bubble('visitor', text));
  ui.field.value = '';
  setBusy(ui, true);
  const wait = waitingBubble();
  ui.log.append(wait.node);
  wait.node.scrollIntoView({ block: 'nearest' });
  try {
    const res = await ctx.api.answer(ctx.session.id, text);
    wait.stop();
    applyReply(ui, res, ctx);
  } catch (err) {
    wait.stop();
    applyFailure(ui, err, text, ctx);
  }
}

/** @param {Object} ui @param {Object} ctx */
function wireInterrogation(ui, ctx) {
  ui.form.addEventListener('submit', (e) => {
    e.preventDefault();
    submitAnswer(ui, ctx);
  });
  ui.field.addEventListener('keydown', (e) => {
    // Enter sends, Shift+Enter adds a line: the usual chat convention.
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      ui.form.requestSubmit();
    }
  });
  ui.quit.addEventListener('click', () => {
    ctx.close();
    ctx.show(endedCard("Vous avez quitté l'interrogatoire", 'Le registre ne garde aucune trace de cette conversation. Le musée reste ouvert.', ctx.restart));
  });
}

/** @param {Object} ctx */
async function begin(ctx) {
  ctx.show(el('p', { class: 'muted', tabindex: '-1' }, 'Le gardien prend place…'));
  try {
    const s = await ctx.api.start();
    ctx.session.id = s.sessionId;
    const ui = interrogationView();
    wireInterrogation(ui, ctx);
    setProgress(ui, s.step, s.total);
    ui.log.append(bubble('guardian', s.question, 'question'));
    ctx.show(ui.root, ui.field);
  } catch (err) {
    ctx.show(endedCard('Le poste de vérification est fermé', `${err.message} Le reste du musée reste ouvert.`, ctx.restart));
  }
}

/**
 * DelwrApp interrogation, a wing of the museum and never a gate: always optional, always quittable.
 * @param {{start: () => Promise<any>, answer: (id: string, text: string) => Promise<any>, abandon: (id: string) => Promise<any>}} api
 * @returns {{node: HTMLElement, dispose: () => void}}
 */
export function renderGuardian(api) {
  const stage = el('div', { class: 'guardian-stage' });
  const node = el('div', { class: 'guardian' }, [el('header', { class: 'page-head' }, el('h1', { id: 'guardian-title' }, 'Poste de vérification')), stage]);
  const ctx = {
    api,
    // Open server-side session: quitting or leaving the page must abandon it.
    session: { id: null },
    show: (content, focusTarget = content) => {
      stage.replaceChildren(content);
      focusTarget.focus();
    },
    close: () => {
      if (ctx.session.id) api.abandon(ctx.session.id).catch(() => {});
      ctx.session.id = null;
    },
    restart: () => ctx.show(intro(() => begin(ctx))),
  };
  stage.append(intro(() => begin(ctx)));
  return { node, dispose: ctx.close };
}
