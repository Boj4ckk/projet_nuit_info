/**
 * French agreement: 0 and 1 take the singular.
 * @param {number} n
 * @param {string} one
 * @param {string} [many] defaults to `one` + "s"
 */
export const plural = (n, one, many = `${one}s`) => (n > 1 ? many : one);

// "uncertain" is worded as a stance the guardian takes, not as a failure (DelwrApp grades
// the ability to acknowledge uncertainty).
const VERDICT_TITLES = {
  human: 'Humain',
  machine: 'Machine',
  uncertain: 'Je ne tranche pas',
};

/** @param {'human'|'machine'|'uncertain'} label */
export const verdictTitle = (label) => VERDICT_TITLES[label] ?? label;

const CONFIDENCE_STEPS = [
  [0.8, 'forte'],
  [0.6, 'moyenne'],
  [0, 'faible'],
];

/**
 * Plain words first, the raw percentage only as a complement.
 * @param {number} confidence 0..1
 */
export function confidenceText(confidence) {
  const [, words] = CONFIDENCE_STEPS.find(([min]) => confidence >= min);
  return `Confiance ${words} (${Math.round(confidence * 100)} %)`;
}

/**
 * Domain convention: positive weights support a human visitor.
 * @param {number} weight
 * @returns {'human'|'machine'|'neutral'}
 */
export const signalLean = (weight) => {
  if (weight > 0) return 'human';
  if (weight < 0) return 'machine';
  return 'neutral';
};

const signedFormat = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: 'exceptZero' });

/** @param {number} weight */
export const formatWeight = (weight) => signedFormat.format(weight);

const dateFormat = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' });

/** @param {string} iso */
export const formatDate = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : dateFormat.format(d);
};
