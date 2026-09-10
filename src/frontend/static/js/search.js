// ==============================================================
// SEARCH — the "add a new film" flow: search, preview, save
// ==============================================================
/*
 * The "add a new film" flow: the search box in the header, its live
 * dropdown of TMDB results, and the full-screen preview overlay shown when
 * a result is clicked (where the user reviews details and decides whether
 * to save it to their collection or wishlist). Loaded once at page load and
 * wires itself up to the header's search elements - nothing here is called
 * from other files.
 */

import { escapeHtml } from './dom.js';
import { createEditionFieldset } from './editions.js';
import { RATING_ICONS } from './rating-icons.js';

const BASE = '/api';

const searchForm = document.getElementById('search-form');
const searchInput = document.getElementById('search-input');
const searchDropdown = document.getElementById('search-dropdown');
const searchOverlay = document.getElementById('search-overlay');
const searchPanel = document.getElementById('search-panel');

// --------------------------------------------------------------
// Calls to our own backend, specific to this search/add flow (see
// api.js for the calls shared across multiple frontend files)
// --------------------------------------------------------------

async function searchMovies(title) {
  const response = await fetch(`${BASE}/search?title=${encodeURIComponent(title)}`);
  if (!response.ok) throw new Error(`Search failed (${response.status})`);
  return response.json();
}

async function previewMovie(tmdbId) {
  const response = await fetch(`${BASE}/search/${tmdbId}/preview`);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Preview failed (${response.status})`);
  }
  return response.json();
}

async function createFilm(payload) {
  const response = await fetch(`${BASE}/films`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Could not add film (${response.status})`);
  }

  return response.json();
}

function tmdbPosterUrl(posterPath, size) {
  return posterPath ? `https://image.tmdb.org/t/p/${size}${posterPath}` : '/posters/missing.jpg';
}

// --------------------------------------------------------------
// The live dropdown: shows matching TMDB titles as the user types
// --------------------------------------------------------------

function closeDropdown() {
  searchDropdown.hidden = true;
  searchDropdown.innerHTML = '';
}

function renderDropdownResults(results, query) {
  searchDropdown.innerHTML = '';
  searchDropdown.hidden = false;

  if (results.length === 0) {
    searchDropdown.innerHTML = `<p class="muted">No TMDB results for "${escapeHtml(query)}".</p>`;
    return;
  }

  for (const result of results) {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = 'search-result';
    item.innerHTML = `
      <img src="${escapeHtml(tmdbPosterUrl(result.poster_path, 'w92'))}" alt="">
      <span>${escapeHtml(result.title)}${result.year ? ` (${result.year})` : ''}</span>
    `;
    item.addEventListener('click', () => {
      closeDropdown();
      searchInput.value = '';
      openPreview(result.tmdb_id);
    });
    searchDropdown.append(item);
  }
}

async function performSearch() {
  const title = searchInput.value.trim();

  if (!title) {
    closeDropdown();
    return;
  }

  searchDropdown.innerHTML = '<p class="muted">Searching…</p>';
  searchDropdown.hidden = false;

  try {
    const results = await searchMovies(title);
    // The input may have changed (or been cleared) while this request was
    // in flight - only render if it still matches what's currently typed.
    if (searchInput.value.trim() === title) {
      renderDropdownResults(results, title);
    }
  } catch (error) {
    if (searchInput.value.trim() === title) {
      searchDropdown.innerHTML = `<p class="error-state">${escapeHtml(error.message)}</p>`;
    }
  }
}

// Debounced so fast typing fires one request after the user pauses, not one
// request per keystroke.
let searchDebounceTimer = null;

searchInput.addEventListener('input', () => {
  clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(performSearch, 250);
});

searchInput.addEventListener('focus', () => {
  if (searchInput.value.trim() && searchDropdown.innerHTML) {
    searchDropdown.hidden = false;
  }
});

searchForm.addEventListener('submit', (event) => {
  event.preventDefault();
  clearTimeout(searchDebounceTimer);
  performSearch();
});

// --------------------------------------------------------------
// The full preview overlay: opened by clicking a dropdown result
// --------------------------------------------------------------

function closeSearch() {
  searchOverlay.hidden = true;
  searchPanel.innerHTML = '';
}

function wireCloseButton() {
  const btn = searchPanel.querySelector('.detail-close');
  if (btn) btn.addEventListener('click', closeSearch);
}

async function openPreview(tmdbId) {
  searchOverlay.hidden = false;
  searchPanel.innerHTML = '<p class="muted">Loading…</p>';

  let preview;
  try {
    preview = await previewMovie(tmdbId);
  } catch (error) {
    searchPanel.innerHTML = `<p class="error-state">${escapeHtml(error.message)}</p>`;
    return;
  }

  if (preview.existing_film_id) {
    searchPanel.innerHTML = `
      <button class="detail-close" type="button" aria-label="Close">&times;</button>
      <p>"${escapeHtml(preview.title)}" is already in your collection.</p>
    `;
    wireCloseButton();
    return;
  }

  const posterUrl = tmdbPosterUrl(preview.poster_path, 'w300');
  const ratingPills = [
    preview.rating_combined !== null ? `<span class="rating-pill">Combined ${preview.rating_combined.toFixed(1)}</span>` : '',
    preview.rating_tmdb !== null ? `<span class="rating-pill">${RATING_ICONS.tmdb}${preview.rating_tmdb}</span>` : '',
    preview.rating_imdb !== null ? `<span class="rating-pill">${RATING_ICONS.imdb}${preview.rating_imdb}</span>` : '',
    preview.rating_rotten_tomatoes !== null ? `<span class="rating-pill">${RATING_ICONS.rotten_tomatoes}${preview.rating_rotten_tomatoes}%</span>` : '',
  ].join('');

  searchPanel.innerHTML = `
    <button class="detail-close" type="button" aria-label="Close">&times;</button>
    <div class="detail-body">
      <div class="detail-poster-frame">
        <img class="detail-poster" src="${escapeHtml(posterUrl)}" alt="${escapeHtml(preview.title)}">
      </div>
      <div class="detail-info">
        <h2>${escapeHtml(preview.title)}${preview.year ? ` (${preview.year})` : ''}</h2>
        ${preview.genres.length ? `<p class="muted">${preview.genres.map(escapeHtml).join(', ')}</p>` : ''}
        ${ratingPills ? `<div class="ratings">${ratingPills}</div>` : ''}
        ${preview.overview ? `<p class="synopsis">${escapeHtml(preview.overview)}</p>` : ''}

        <h3>Physical Copy</h3>
        <label class="checkbox-row"><input type="checkbox" id="owns-copy"> I own a physical copy</label>
        <div id="edition-forms"></div>
        <button type="button" id="add-another-edition" class="secondary-btn" hidden>+ Add another edition</button>

        <div class="form-actions">
          <button type="button" id="save-film-btn">Save to Collection</button>
          <button type="button" id="add-watchlist-btn" class="secondary-btn watchlist-btn">+ Add to Wishlist</button>
          <span id="save-error" class="error-state"></span>
        </div>
      </div>
    </div>
  `;
  wireCloseButton();

  // "I own a physical copy" reveals one edition form (from editions.js);
  // "+ Add another edition" appends more, for a multi-format copy (e.g. both
  // the Blu-ray and the DVD).
  const editionForms = [];
  const editionFormsContainer = searchPanel.querySelector('#edition-forms');
  const addAnotherBtn = searchPanel.querySelector('#add-another-edition');
  const ownsCopyCheckbox = searchPanel.querySelector('#owns-copy');

  function addEditionForm() {
    const { element, collect } = createEditionFieldset(preview.cuts);
    editionFormsContainer.append(element);
    editionForms.push(collect);
  }

  ownsCopyCheckbox.addEventListener('change', () => {
    if (ownsCopyCheckbox.checked) {
      addAnotherBtn.hidden = false;
      if (editionForms.length === 0) addEditionForm();
    } else {
      editionFormsContainer.innerHTML = '';
      editionForms.length = 0;
      addAnotherBtn.hidden = true;
    }
  });

  addAnotherBtn.addEventListener('click', addEditionForm);

  function buildPayload({ isWatchlist }) {
    return {
      tmdb_id: preview.tmdb_id,
      title: preview.title,
      year: preview.year,
      imdb_id: preview.imdb_id,
      rating_tmdb: preview.rating_tmdb,
      rating_imdb: preview.rating_imdb,
      rating_rotten_tomatoes: preview.rating_rotten_tomatoes,
      overview: preview.overview,
      collection_name: preview.collection_name,
      poster_path: preview.poster_path,
      genres: preview.genres,
      cast: preview.cast,
      crew: preview.crew,
      cuts: preview.cuts,
      // A watchlist entry has no physical copy yet, so editions never apply there.
      editions: isWatchlist ? [] : editionForms.map((collect) => collect()),
      is_watchlist: isWatchlist,
    };
  }

  async function handleSave(isWatchlist) {
    const errorEl = searchPanel.querySelector('#save-error');
    errorEl.textContent = '';

    try {
      await createFilm(buildPayload({ isWatchlist }));
      closeSearch();
      window.dispatchEvent(new CustomEvent('film-collection-changed'));
    } catch (error) {
      errorEl.textContent = error.message;
    }
  }

  searchPanel.querySelector('#save-film-btn').addEventListener('click', () => handleSave(false));
  searchPanel.querySelector('#add-watchlist-btn').addEventListener('click', () => handleSave(true));
}

// --------------------------------------------------------------
// Closing the overlay/dropdown: clicking outside, or pressing Escape
// --------------------------------------------------------------

searchOverlay.addEventListener('click', (event) => {
  if (event.target === searchOverlay) closeSearch();
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (!searchOverlay.hidden) closeSearch();
  if (!searchDropdown.hidden) closeDropdown();
});

document.addEventListener('click', (event) => {
  if (!searchDropdown.hidden && !event.target.closest('#search-form')) {
    closeDropdown();
  }
});
