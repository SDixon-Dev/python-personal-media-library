// ==============================================================
// DOM — shared escapeHtml() helper used across the frontend
// ==============================================================
/*
 * One tiny, widely-used helper: every other frontend file that builds HTML
 * from data it didn't write itself (a film title, a director's name, ...)
 * calls escapeHtml() first, so that data can never be mistaken for actual
 * HTML tags/attributes when it's inserted via `.innerHTML =`.
 */

export function escapeHtml(value) {
  if (value === null || value === undefined) return '';

  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}
