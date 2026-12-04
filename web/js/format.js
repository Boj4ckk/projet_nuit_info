/**
 * French agreement: 0 and 1 take the singular.
 * @param {number} n
 * @param {string} one
 * @param {string} [many] defaults to `one` + "s"
 */
export const plural = (n, one, many = `${one}s`) => (n > 1 ? many : one);
