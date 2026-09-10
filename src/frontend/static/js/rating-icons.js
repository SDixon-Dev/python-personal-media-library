// ==============================================================
// RATING ICONS — inline-SVG marks for each rating source
// ==============================================================
/*
 * Inline-SVG marks identifying each rating source, shown next to its score
 * with no text label. These are hand-drawn, detailed brand-colored
 * recreations rather than the platforms' exact official artwork (no tool
 * available here can fetch a raw image/SVG file, only summarized page
 * text) - close enough to recognize at a glance in this personal,
 * non-public app.
 */

export const RATING_ICONS = {
  tmdb: `
    <svg class="rating-icon" viewBox="0 0 32 32" aria-hidden="true">
      <rect x="1" y="1" width="30" height="30" rx="7" fill="#0d253f"/>
      <circle cx="12" cy="16" r="9" fill="#01b4e4"/>
      <circle cx="20" cy="16" r="9" fill="#90cea1"/>
    </svg>
  `,
  imdb: `
    <svg class="rating-icon" viewBox="0 0 64 32" aria-hidden="true">
      <rect width="64" height="32" rx="5" fill="#f5c518"/>
      <text x="32" y="23" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-weight="800" font-size="19" letter-spacing="-0.5" fill="#000000">IMDb</text>
    </svg>
  `,
  rotten_tomatoes: `
    <svg class="rating-icon" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="18" r="12" fill="#fa320a"/>
      <path d="M10 8 C12 11 14 12 16 12 C18 12 20 11 22 8" stroke="#3a7d23" stroke-width="3" fill="none" stroke-linecap="round"/>
      <ellipse cx="11" cy="13" rx="3" ry="2" fill="#ffffff" fill-opacity="0.25"/>
    </svg>
  `,
  letterboxd: `
    <svg class="rating-icon" viewBox="0 0 64 24" aria-hidden="true">
      <circle cx="20" cy="12" r="12" fill="#00e054"/>
      <circle cx="32" cy="12" r="12" fill="#ff8000" fill-opacity="0.85"/>
      <circle cx="44" cy="12" r="12" fill="#40bcf4" fill-opacity="0.85"/>
    </svg>
  `,
};
