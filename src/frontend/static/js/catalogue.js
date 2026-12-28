// ==============================================================
// CATALOGUE — browse page: the filter bar and the poster grid
// ==============================================================
/*
 * The browse page: the filter bar at the top and the poster grid below it.
 * This is the file loaded on every page view (index.html's main script),
 * and everything in it revolves around one idea:
 *
 *   `state` (below) holds every current filter/sort/search value. Any time
 *   the user changes one, we update `state`, then call refresh() to re-fetch
 *   matching films from the backend and redraw the grid. There's no
 *   framework keeping the UI "in sync" with `state` automatically - each
 *   filter's own click handler is responsible for both updating `state` and
 *   triggering a re-render, which is what onFiltersChanged() bundles
 *   together for most filters (see below).
 *
 * Reading order in this file:
 *   1. `state` + its DOM references
 *   2. The reusable dropdown-tile component every filter (except Genre and
 *      Director) is built from
 *   3. Each filter's own wiring (view toggle, genre, director, ...)
 *   4. Active-filter chips (the removable "Format: Blu-ray" tags)
 *   5. Rendering the poster grid itself
 *   6. Talking to the backend (refresh, refreshFilterOptions) and startup
 */

import { listFilms, getFilters, markWatchlistSeen, markWatchlistBought } from './api.js';
import { openDetail } from './detail.js';
import { escapeHtml } from './dom.js';

// The single source of truth for "what is currently being browsed" - every
// value here maps directly to a query-string parameter the backend's
// GET /api/films understands (see backend/services/film_queries.py).
const state = {
  watched: null, // null | true | false
  format: null, // null | 'Blu-ray' | 'DVD' | 'both'
  three_d: null, // null | true
  genres: [], // multi-select, OR'd together
  bbfc: '',
  director: '',
  aspect_ratio: '',
  sound_category: null, // null | 'Dolby Atmos' | 'DTS-HD Master Audio' | 'Dolby Digital' | 'Dolby TrueHD' | 'PCM/LPCM'
  runtime_bucket: null, // null | 'under_1h30' | '1h30_2h' | '2h_2h30' | 'over_2h30'
  sort: 'title',
  watchlist: false,
  q: '',
};

// BBFC ratings come back from the API alphabetically (12, 12A, 15, 18, PG,
// U) - this reorders them into the sequence people actually expect.
const BBFC_ORDER = ['U', 'PG', '12A', '12', '15', '18'];

function sortBbfcRatings(ratings) {
  return [...ratings].sort((a, b) => {
    const ai = BBFC_ORDER.indexOf(a);
    const bi = BBFC_ORDER.indexOf(b);
    if (ai === -1 && bi === -1) return a.localeCompare(b);
    if (ai === -1) return 1;
    if (bi === -1) return -1;
    return ai - bi;
  });
}

const grid = document.getElementById('grid');
const directorInput = document.getElementById('director-input');
const directorPanel = document.getElementById('director-panel');
const resultCount = document.getElementById('result-count');
const activeFiltersBar = document.getElementById('active-filters');
const clearFiltersButton = document.getElementById('clear-filters');
const librarySearchInput = document.getElementById('library-search-input');

const genreToggle = document.getElementById('genre-toggle');
const genrePanel = document.getElementById('genre-panel');

// Marks one button as the active/selected one within a group, by id prefix
// (e.g. "view-buttons" selects all `#view-buttons button` elements). Used
// directly by the Collection/Watchlist toggle further down; the dropdown
// filters below have their own similar syncActiveOptions() instead, since
// their options live in a hidden panel rather than always-visible buttons.
function setActiveButton(groupId, button) {
  document.querySelectorAll(`#${groupId} button`).forEach((b) => b.classList.remove('active'));
  button.classList.add('active');
}

// --------------------------------------------------------------
// Single-select dropdown tiles (Format/Watched/Sound/Runtime/Sort/BBFC/
// Aspect Ratio)
// --------------------------------------------------------------
// A toggle button showing the current selection, opening a panel of
// options below it on click. Picking one sets state, updates the toggle
// label, and closes the panel - unlike Genre's multi-select popover, which
// stays open so several genres can be picked in a row.

function createSingleSelectDropdown({
  containerId,
  toggleId,
  panelId,
  stateKey,
  parse = (v) => (v === '' ? null : v),
  serialize = (v) => (v === null || v === undefined ? '' : String(v)),
  labelFor,
  defaultLabel,
  onSelect,
}) {
  const toggle = document.getElementById(toggleId);
  const panel = document.getElementById(panelId);

  function updateToggleLabel() {
    const raw = serialize(state[stateKey]);
    toggle.textContent = raw !== '' ? (labelFor ? labelFor(state[stateKey]) : raw) : defaultLabel;
  }

  function syncActiveOptions() {
    const raw = serialize(state[stateKey]);
    panel.querySelectorAll('button').forEach((button) => {
      button.classList.toggle('active', (button.dataset.value ?? '') === raw);
    });
  }

  panel.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;

    state[stateKey] = parse(button.dataset.value ?? '');
    updateToggleLabel();
    syncActiveOptions();
    panel.hidden = true;
    (onSelect ?? onFiltersChanged)();
  });

  toggle.addEventListener('click', () => {
    panel.hidden = !panel.hidden;
  });

  document.addEventListener('click', (event) => {
    if (!panel.hidden && !event.target.closest(`#${containerId}`)) {
      panel.hidden = true;
    }
  });

  return { toggle, panel, updateToggleLabel, syncActiveOptions };
}

// Human-readable labels for state values that aren't already display-ready
// (e.g. state.format stores "both", but the toggle button should say
// "Blu-ray & DVD"). Used by the labelFor option below and by the active
// filter chips further down.
const FORMAT_LABELS = { 'Blu-ray': 'Blu-ray', DVD: 'DVD', both: 'Blu-ray & DVD' };
const RUNTIME_BUCKET_LABELS = {
  under_1h30: 'Under 1h30',
  '1h30_2h': '1h30–2h',
  '2h_2h30': '2h–2h30',
  over_2h30: 'Over 2h30',
};
const SORT_LABELS = {
  title: 'Title',
  rating_combined: 'Highest Rated',
  rating_user: 'My Rating',
  year_desc: 'Newest',
  year_asc: 'Oldest',
};

// One createSingleSelectDropdown() call per filter tile in the top bar
// (except Genre and Director, which have their own bespoke popovers further
// down). Each returned object is kept around so other code (clearFilter(),
// the view-toggle switch, refreshFilterOptions()) can tell that dropdown to
// redraw itself after `state` changes some other way.

const formatDropdown = createSingleSelectDropdown({
  containerId: 'format-dropdown', toggleId: 'format-toggle', panelId: 'format-panel',
  stateKey: 'format', labelFor: (v) => FORMAT_LABELS[v] ?? v, defaultLabel: 'Any',
});

const threeDDropdown = createSingleSelectDropdown({
  containerId: 'three-d-dropdown', toggleId: 'three-d-toggle', panelId: 'three-d-panel',
  stateKey: 'three_d',
  parse: (v) => (v === '' ? null : true),
  serialize: (v) => (v ? 'true' : ''),
  labelFor: () => '3D Only', defaultLabel: 'All',
});

const watchedDropdown = createSingleSelectDropdown({
  containerId: 'watched-dropdown', toggleId: 'watched-toggle', panelId: 'watched-panel',
  stateKey: 'watched',
  parse: (v) => (v === '' ? null : v === 'true'),
  serialize: (v) => (v === null ? '' : String(v)),
  labelFor: (v) => (v ? 'Watched' : 'Unwatched'),
  defaultLabel: 'All',
});

const soundDropdown = createSingleSelectDropdown({
  containerId: 'sound-dropdown', toggleId: 'sound-toggle', panelId: 'sound-panel',
  stateKey: 'sound_category', defaultLabel: 'Any',
});

const runtimeDropdown = createSingleSelectDropdown({
  containerId: 'runtime-dropdown', toggleId: 'runtime-toggle', panelId: 'runtime-panel',
  stateKey: 'runtime_bucket', labelFor: (v) => RUNTIME_BUCKET_LABELS[v] ?? v, defaultLabel: 'Any',
});

const bbfcDropdown = createSingleSelectDropdown({
  containerId: 'bbfc-dropdown', toggleId: 'bbfc-toggle', panelId: 'bbfc-panel',
  stateKey: 'bbfc', defaultLabel: 'All',
});

const aspectRatioDropdown = createSingleSelectDropdown({
  containerId: 'aspect-ratio-dropdown', toggleId: 'aspect-ratio-toggle', panelId: 'aspect-ratio-panel',
  stateKey: 'aspect_ratio', defaultLabel: 'All',
});

// Sort always has an active option (there's no "unsorted" state) and isn't
// shown as a filter chip, so it refreshes the grid directly instead of
// going through onFiltersChanged().
createSingleSelectDropdown({
  containerId: 'sort-dropdown', toggleId: 'sort-toggle', panelId: 'sort-panel',
  stateKey: 'sort', labelFor: (v) => SORT_LABELS[v] ?? v, defaultLabel: 'Title',
  onSelect: () => refresh(),
});

// BBFC and Aspect Ratio have DB-driven option lists (unlike the fixed
// dropdowns above), so their panel buttons are (re)created whenever
// refreshFilterOptions() runs. Each dropdown's panel click listener above
// uses event delegation, so it keeps working across these rebuilds without
// needing to re-wire each button.
function renderDynamicOptions(panelId, values) {
  const panel = document.getElementById(panelId);
  panel.innerHTML = '';

  const allButton = document.createElement('button');
  allButton.type = 'button';
  allButton.className = 'multiselect-option';
  allButton.dataset.value = '';
  allButton.textContent = 'All';
  panel.append(allButton);

  for (const value of values) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'multiselect-option';
    button.dataset.value = value;
    button.textContent = value;
    panel.append(button);
  }
}

// --------------------------------------------------------------
// Live library search
// --------------------------------------------------------------
// Filters the current view (Collection or Watchlist) by title as you type.
// Debounced so fast typing doesn't fire a request per keystroke.

let searchDebounceTimer = null;

librarySearchInput.addEventListener('input', () => {
  clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    state.q = librarySearchInput.value.trim();
    refresh();
  }, 200);
});

// --------------------------------------------------------------
// View toggle: Collection vs Watchlist
// --------------------------------------------------------------
// Watchlist films are a fundamentally different browsing mode (no
// editions/format/watched status yet), so switching clears the filters
// that don't apply there.

document.querySelectorAll('#view-buttons button').forEach((button) => {
  button.addEventListener('click', () => {
    setActiveButton('view-buttons', button);
    state.watchlist = button.dataset.value === 'watchlist';
    // Lets the stylesheet switch the page to the wishlist colour
    document.body.classList.toggle('wishlist-view', state.watchlist);

    document.getElementById('watched-dropdown').hidden = state.watchlist;
    document.getElementById('format-dropdown').hidden = state.watchlist;

    state.watched = null;
    state.format = null;
    watchedDropdown.updateToggleLabel();
    watchedDropdown.syncActiveOptions();
    formatDropdown.updateToggleLabel();
    formatDropdown.syncActiveOptions();

    refreshFilterOptions();
    onFiltersChanged();
  });
});

// --------------------------------------------------------------
// Genre multi-select popover
// --------------------------------------------------------------

let availableGenres = [];

function renderGenreToggleLabel() {
  genreToggle.textContent = state.genres.length ? `Genre (${state.genres.length})` : 'All';
}

function renderGenrePanel() {
  genrePanel.innerHTML = '';

  for (const genre of availableGenres) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'multiselect-option';
    if (state.genres.includes(genre)) button.classList.add('active');
    button.textContent = genre;

    button.addEventListener('click', () => {
      if (state.genres.includes(genre)) {
        state.genres = state.genres.filter((g) => g !== genre);
      } else {
        state.genres = [...state.genres, genre];
      }
      renderGenreToggleLabel();
      onFiltersChanged(); // re-renders this panel with the new active state
    });

    genrePanel.append(button);
  }
}

genreToggle.addEventListener('click', () => {
  genrePanel.hidden = !genrePanel.hidden;
});

document.addEventListener('click', (event) => {
  if (!genrePanel.hidden && !event.target.closest('#genre-multiselect')) {
    genrePanel.hidden = true;
  }
});

// --------------------------------------------------------------
// Director type-ahead combobox
// --------------------------------------------------------------
// A plain <select> with 200+ names is slow to use, so this is a text input
// that filters the suggestion list as you type (single-select - picking a
// suggestion sets the exact director name the backend filter matches
// against).

let availableDirectors = [];

function renderDirectorPanel() {
  const query = directorInput.value.trim().toLowerCase();
  const matches = query
    ? availableDirectors.filter((name) => name.toLowerCase().includes(query))
    : availableDirectors;

  directorPanel.innerHTML = '';

  if (matches.length === 0) {
    const empty = document.createElement('span');
    empty.className = 'multiselect-empty';
    empty.textContent = 'No directors match';
    directorPanel.append(empty);
    return;
  }

  for (const name of matches) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'multiselect-option';
    if (state.director === name) button.classList.add('active');
    button.textContent = name;

    button.addEventListener('click', () => {
      state.director = name;
      directorInput.value = name;
      directorPanel.hidden = true;
      onFiltersChanged();
    });

    directorPanel.append(button);
  }
}

directorInput.addEventListener('input', () => {
  renderDirectorPanel();
  directorPanel.hidden = false;

  // Only re-filter the grid when the box is cleared entirely - typing a
  // partial name is just narrowing the suggestion list, not yet a selection,
  // so it shouldn't refetch on every keystroke.
  if (!directorInput.value.trim() && state.director) {
    state.director = '';
    onFiltersChanged();
  }
});

directorInput.addEventListener('focus', () => {
  renderDirectorPanel();
  directorPanel.hidden = false;
});

document.addEventListener('click', (event) => {
  if (!directorPanel.hidden && !event.target.closest('#director-combobox')) {
    directorPanel.hidden = true;
  }
});

// --------------------------------------------------------------
// Active-filter chips
// --------------------------------------------------------------
// Without this, it's easy to leave a filter (e.g. BBFC 18) active from
// earlier browsing and be confused why a later search returns almost
// nothing, since filters combine (AND) with no other indication of what's
// currently applied.

function activeFilterChips() {
  const chips = [];

  if (state.watched !== null) {
    chips.push({ key: 'watched', label: state.watched ? 'Watched' : 'Unwatched' });
  }
  if (state.format !== null) {
    chips.push({ key: 'format', label: `Format: ${FORMAT_LABELS[state.format] ?? state.format}` });
  }
  if (state.three_d !== null) {
    chips.push({ key: 'three_d', label: '3D Only' });
  }
  for (const genre of state.genres) {
    chips.push({ key: 'genre', value: genre, label: `Genre: ${genre}` });
  }
  if (state.bbfc) {
    chips.push({ key: 'bbfc', label: `BBFC: ${state.bbfc}` });
  }
  if (state.director) {
    chips.push({ key: 'director', label: `Director: ${state.director}` });
  }
  if (state.aspect_ratio) {
    chips.push({ key: 'aspect_ratio', label: `Aspect Ratio: ${state.aspect_ratio}` });
  }
  if (state.sound_category !== null) {
    chips.push({ key: 'sound_category', label: `Sound: ${state.sound_category}` });
  }
  if (state.runtime_bucket !== null) {
    chips.push({ key: 'runtime_bucket', label: `Runtime: ${RUNTIME_BUCKET_LABELS[state.runtime_bucket]}` });
  }

  return chips;
}

function clearFilter(key, value) {
  if (key === 'watched') {
    state.watched = null;
    watchedDropdown.updateToggleLabel();
    watchedDropdown.syncActiveOptions();
  } else if (key === 'format') {
    state.format = null;
    formatDropdown.updateToggleLabel();
    formatDropdown.syncActiveOptions();
  } else if (key === 'three_d') {
    state.three_d = null;
    threeDDropdown.updateToggleLabel();
    threeDDropdown.syncActiveOptions();
  } else if (key === 'genre') {
    state.genres = state.genres.filter((g) => g !== value);
    renderGenreToggleLabel();
  } else if (key === 'bbfc') {
    state.bbfc = '';
    bbfcDropdown.updateToggleLabel();
    bbfcDropdown.syncActiveOptions();
  } else if (key === 'director') {
    state.director = '';
    directorInput.value = '';
  } else if (key === 'aspect_ratio') {
    state.aspect_ratio = '';
    aspectRatioDropdown.updateToggleLabel();
    aspectRatioDropdown.syncActiveOptions();
  } else if (key === 'sound_category') {
    state.sound_category = null;
    soundDropdown.updateToggleLabel();
    soundDropdown.syncActiveOptions();
  } else if (key === 'runtime_bucket') {
    state.runtime_bucket = null;
    runtimeDropdown.updateToggleLabel();
    runtimeDropdown.syncActiveOptions();
  }

  onFiltersChanged();
}

function clearAllFilters() {
  state.watched = null;
  state.format = null;
  state.three_d = null;
  state.genres = [];
  state.bbfc = '';
  state.director = '';
  state.aspect_ratio = '';
  state.sound_category = null;
  state.runtime_bucket = null;

  for (const dropdown of [watchedDropdown, formatDropdown, threeDDropdown, soundDropdown, runtimeDropdown, bbfcDropdown, aspectRatioDropdown]) {
    dropdown.updateToggleLabel();
    dropdown.syncActiveOptions();
  }
  renderGenreToggleLabel();
  directorInput.value = '';
  onFiltersChanged();
}

function renderActiveFilters() {
  const chips = activeFilterChips();

  activeFiltersBar.innerHTML = '';
  activeFiltersBar.hidden = chips.length === 0;
  clearFiltersButton.hidden = chips.length === 0;

  for (const chip of chips) {
    const chipEl = document.createElement('span');
    chipEl.className = 'filter-chip';
    chipEl.innerHTML = `${escapeHtml(chip.label)} <button type="button" aria-label="Remove filter">&times;</button>`;
    chipEl.querySelector('button').addEventListener('click', () => clearFilter(chip.key, chip.value));
    activeFiltersBar.append(chipEl);
  }
}

clearFiltersButton.addEventListener('click', clearAllFilters);

function onFiltersChanged() {
  renderGenrePanel();
  renderActiveFilters();
  refresh();
}

// --------------------------------------------------------------
// Rendering the poster grid itself
// --------------------------------------------------------------

function tileMeta(film) {
  const bits = [];

  if (film.year) bits.push(String(film.year));
  if (film.rating_combined !== null) bits.push(`★ ${film.rating_combined.toFixed(1)}`);
  if (film.watched) bits.push('Watched');

  return bits.join(' · ');
}

async function handleWatchlistAction(filmId, action) {
  try {
    if (action === 'seen') {
      // Marks it seen; it stays on the watchlist until it's bought.
      await markWatchlistSeen(filmId);
    } else {
      await markWatchlistBought(filmId);
    }
    window.dispatchEvent(new CustomEvent('film-collection-changed'));
  } catch (error) {
    console.error('Failed to update watchlist film', error);
  }
}

function renderGrid(films) {
  grid.innerHTML = '';
  const label = state.watchlist ? 'ON WISHLIST' : films.length === 1 ? 'FILM' : 'FILMS';
  resultCount.innerHTML = `<span class="count-number">${films.length}</span><span class="count-label">${label}</span>`;

  if (films.length === 0) {
    const empty = document.createElement('p');
    empty.className = 'empty-state';
    if (state.q) {
      empty.textContent = `No films found for "${state.q}".`;
    } else if (state.watchlist) {
      empty.textContent = 'Your wishlist is empty.';
    } else {
      empty.textContent = 'No films match these filters.';
    }
    grid.append(empty);
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const film of films) {
    const tile = document.createElement('button');
    tile.type = 'button';
    tile.className = 'tile';
    tile.addEventListener('click', () => openDetail(film.id));

    const posterWrap = document.createElement('div');
    posterWrap.className = 'tile-poster-wrap';

    const img = document.createElement('img');
    img.src = film.poster_url ?? '/posters/missing.jpg';
    img.alt = film.title;
    img.loading = 'lazy';

    const hoverPanel = document.createElement('div');
    hoverPanel.className = 'tile-hover-panel';

    const hoverLines = [];
    if (film.rating_combined !== null) hoverLines.push(`Rating: ${film.rating_combined.toFixed(1)}`);
    if (film.bbfc) hoverLines.push(`BBFC: ${film.bbfc}`);
    if (film.formats.length) hoverLines.push(film.formats.join(' + '));
    if (!state.watchlist) hoverLines.push(film.watched ? 'Watched' : 'Unwatched');

    hoverPanel.innerHTML = hoverLines.map((line) => `<span>${escapeHtml(line)}</span>`).join('');

    posterWrap.append(img, hoverPanel);

    const info = document.createElement('div');
    info.className = 'tile-info';

    const title = document.createElement('div');
    title.className = 'tile-title';
    title.textContent = film.title;

    const meta = document.createElement('div');
    meta.className = 'tile-meta';
    meta.textContent = tileMeta(film);

    info.append(title, meta);
    tile.append(posterWrap, info);

    if (state.watchlist) {
      const actions = document.createElement('div');
      actions.className = 'watchlist-tile-actions';

      const seenBtn = document.createElement('button');
      seenBtn.type = 'button';
      seenBtn.className = 'watchlist-action-btn';
      seenBtn.textContent = 'Seen It';
      seenBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        handleWatchlistAction(film.id, 'seen');
      });

      const boughtBtn = document.createElement('button');
      boughtBtn.type = 'button';
      boughtBtn.className = 'watchlist-action-btn';
      boughtBtn.textContent = 'Bought It';
      boughtBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        handleWatchlistAction(film.id, 'bought');
      });

      // Once seen, the Seen It button goes and a badge on the poster says so.
      if (film.watched) {
        const seenBadge = document.createElement('span');
        seenBadge.className = 'seen-badge';
        seenBadge.textContent = '✓ Seen';
        posterWrap.append(seenBadge);
        actions.append(boughtBtn);
      } else {
        actions.append(seenBtn, boughtBtn);
      }
      tile.append(actions);
    }

    fragment.append(tile);
  }

  grid.append(fragment);
}

// --------------------------------------------------------------
// Talking to the backend
// --------------------------------------------------------------

// Re-fetches films matching the current `state` and redraws the grid. This
// is the one function nearly every filter/sort/search action ends up
// calling (either directly, or via onFiltersChanged() further up).
async function refresh() {
  grid.setAttribute('aria-busy', 'true');

  try {
    const films = await listFilms(state);
    renderGrid(films);
  } catch (error) {
    grid.innerHTML = '';
    const message = document.createElement('p');
    message.className = 'error-state';
    message.textContent = error.message;
    grid.append(message);
  } finally {
    grid.removeAttribute('aria-busy');
  }
}

// Re-fetches which values are actually available to filter by right now
// (see GET /api/films/filters) and redraws every dropdown that depends on
// it - called on startup, whenever Collection/Watchlist is switched, and
// whenever a film is added/edited/deleted (a new genre or BBFC rating might
// now exist, or an old one might no longer be present).
async function refreshFilterOptions() {
  try {
    const filters = await getFilters(state.watchlist);
    availableGenres = filters.genres;
    state.genres = state.genres.filter((g) => availableGenres.includes(g));
    renderGenreToggleLabel();
    renderGenrePanel();

    // Prune a stale selection before rendering, so a rating/ratio that no
    // longer exists in this view (e.g. after switching Collection/Watchlist)
    // doesn't silently keep filtering with no option shown as selected.
    if (state.bbfc && !filters.bbfc_ratings.includes(state.bbfc)) {
      state.bbfc = '';
    }
    renderDynamicOptions('bbfc-panel', sortBbfcRatings(filters.bbfc_ratings));
    bbfcDropdown.updateToggleLabel();
    bbfcDropdown.syncActiveOptions();

    if (state.aspect_ratio && !filters.aspect_ratios.includes(state.aspect_ratio)) {
      state.aspect_ratio = '';
    }
    renderDynamicOptions('aspect-ratio-panel', filters.aspect_ratios);
    aspectRatioDropdown.updateToggleLabel();
    aspectRatioDropdown.syncActiveOptions();

    availableDirectors = filters.directors;
    if (state.director && !availableDirectors.includes(state.director)) {
      state.director = '';
      directorInput.value = '';
    }
  } catch (error) {
    console.error('Failed to load filter options', error);
  }
}

// Fired by search.js/detail.js after any add/edit/delete, so the grid and
// filter options that depend on the collection's contents both stay current
// without this file needing to know exactly what changed.
window.addEventListener('film-collection-changed', () => {
  refreshFilterOptions();
  refresh();
});

// --------------------------------------------------------------
// Startup: load filter options, then the initial grid
// --------------------------------------------------------------

async function init() {
  await refreshFilterOptions();
  await refresh();
}

init();
