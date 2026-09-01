import { listFilms, getFilters, markWatchlistSeen, markWatchlistBought } from './api.js';
import { openDetail } from './detail.js';
import { escapeHtml } from './dom.js';

const state = {
  watched: null, // null | true | false
  format: null, // null | 'Blu-ray' | 'DVD' | 'both'
  genres: [], // multi-select, OR'd together
  bbfc: '',
  sort: 'title',
  watchlist: false,
  q: '',
};

const grid = document.getElementById('grid');
const bbfcSelect = document.getElementById('bbfc-select');
const sortSelect = document.getElementById('sort-select');
const resultCount = document.getElementById('result-count');
const activeFiltersBar = document.getElementById('active-filters');
const clearFiltersButton = document.getElementById('clear-filters');
const watchedGroup = document.getElementById('watched-group');
const formatGroup = document.getElementById('format-group');
const librarySearchInput = document.getElementById('library-search-input');

const genreToggle = document.getElementById('genre-toggle');
const genrePanel = document.getElementById('genre-panel');

function setActiveButton(groupId, button) {
  document.querySelectorAll(`#${groupId} button`).forEach((b) => b.classList.remove('active'));
  button.classList.add('active');
}

function selectDefaultButton(groupId) {
  const defaultButton = document.querySelector(`#${groupId} button[data-value=""]`);
  if (defaultButton) setActiveButton(groupId, defaultButton);
}

function wireButtonGroup(groupId, stateKey, parse) {
  document.querySelectorAll(`#${groupId} button`).forEach((button) => {
    button.addEventListener('click', () => {
      // Clicking an already-active (non-default) button again deselects it,
      // reverting to the group's default ("All"/"Any") rather than staying stuck.
      if (button.classList.contains('active') && button.dataset.value !== '') {
        clearFilter(stateKey);
        return;
      }

      state[stateKey] = parse(button.dataset.value ?? '');
      setActiveButton(groupId, button);
      onFiltersChanged();
    });
  });
}

wireButtonGroup('watched-buttons', 'watched', (v) => (v === '' ? null : v === 'true'));
wireButtonGroup('format-buttons', 'format', (v) => (v === '' ? null : v));

bbfcSelect.addEventListener('change', () => {
  state.bbfc = bbfcSelect.value;
  onFiltersChanged();
});

sortSelect.addEventListener('change', () => {
  state.sort = sortSelect.value;
  refresh();
});

// --- Live library search: filters the current view (Collection or
// Watchlist) by title as you type. Debounced so fast typing doesn't fire a
// request per keystroke. ---

let searchDebounceTimer = null;

librarySearchInput.addEventListener('input', () => {
  clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    state.q = librarySearchInput.value.trim();
    refresh();
  }, 200);
});

// --- View toggle: Collection vs Watchlist. Watchlist films are a
// fundamentally different browsing mode (no editions/format/watched status
// yet), so switching clears the filters that don't apply there. ---

document.querySelectorAll('#view-buttons button').forEach((button) => {
  button.addEventListener('click', () => {
    setActiveButton('view-buttons', button);
    state.watchlist = button.dataset.value === 'watchlist';

    watchedGroup.hidden = state.watchlist;
    formatGroup.hidden = state.watchlist;

    state.watched = null;
    state.format = null;
    selectDefaultButton('watched-buttons');
    selectDefaultButton('format-buttons');

    refreshFilterOptions();
    onFiltersChanged();
  });
});

// --- Genre multi-select popover ---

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

// --- Active-filter chips: without this, it's easy to leave a filter (e.g.
// BBFC 18) active from earlier browsing and be confused why a later search
// returns almost nothing, since filters combine (AND) with no other
// indication of what's currently applied. ---

const FORMAT_LABELS = { 'Blu-ray': 'Blu-ray', DVD: 'DVD', both: 'Blu-ray & DVD' };

function activeFilterChips() {
  const chips = [];

  if (state.watched !== null) {
    chips.push({ key: 'watched', label: state.watched ? 'Watched' : 'Unwatched' });
  }
  if (state.format !== null) {
    chips.push({ key: 'format', label: `Format: ${FORMAT_LABELS[state.format] ?? state.format}` });
  }
  for (const genre of state.genres) {
    chips.push({ key: 'genre', value: genre, label: `Genre: ${genre}` });
  }
  if (state.bbfc) {
    chips.push({ key: 'bbfc', label: `BBFC: ${state.bbfc}` });
  }

  return chips;
}

function clearFilter(key, value) {
  if (key === 'watched') {
    state.watched = null;
    selectDefaultButton('watched-buttons');
  } else if (key === 'format') {
    state.format = null;
    selectDefaultButton('format-buttons');
  } else if (key === 'genre') {
    state.genres = state.genres.filter((g) => g !== value);
    renderGenreToggleLabel();
  } else if (key === 'bbfc') {
    state.bbfc = '';
    bbfcSelect.value = '';
  }

  onFiltersChanged();
}

function clearAllFilters() {
  state.watched = null;
  state.format = null;
  state.genres = [];
  state.bbfc = '';
  selectDefaultButton('watched-buttons');
  selectDefaultButton('format-buttons');
  renderGenreToggleLabel();
  bbfcSelect.value = '';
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
      // Removes it from the watchlist only - does NOT add it to the collection.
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
  const label = state.watchlist ? 'ON WATCHLIST' : films.length === 1 ? 'FILM' : 'FILMS';
  resultCount.innerHTML = `<span class="count-number">${films.length}</span><span class="count-label">${label}</span>`;

  if (films.length === 0) {
    const empty = document.createElement('p');
    empty.className = 'empty-state';
    if (state.q) {
      empty.textContent = `No films found for "${state.q}".`;
    } else if (state.watchlist) {
      empty.textContent = 'Your watchlist is empty.';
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

      actions.append(seenBtn, boughtBtn);
      tile.append(actions);
    }

    fragment.append(tile);
  }

  grid.append(fragment);
}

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

function populateSelect(select, values) {
  const previousValue = select.value;

  // Keep only the first ("All") option, then repopulate - avoids
  // accumulating duplicates when this is called again after the
  // collection changes (a new genre/BBFC rating may now exist).
  while (select.options.length > 1) {
    select.remove(1);
  }

  for (const value of values) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = value;
    select.append(option);
  }

  if (values.includes(previousValue)) {
    select.value = previousValue;
  }
}

async function refreshFilterOptions() {
  try {
    const filters = await getFilters(state.watchlist);
    availableGenres = filters.genres;
    state.genres = state.genres.filter((g) => availableGenres.includes(g));
    renderGenreToggleLabel();
    renderGenrePanel();
    populateSelect(bbfcSelect, filters.bbfc_ratings);
  } catch (error) {
    console.error('Failed to load filter options', error);
  }
}

window.addEventListener('film-collection-changed', () => {
  refreshFilterOptions();
  refresh();
});

async function init() {
  await refreshFilterOptions();
  await refresh();
}

init();
