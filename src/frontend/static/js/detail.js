// ==============================================================
// DETAIL — the film detail overlay: view, edit, refresh, delete
// ==============================================================
/*
 * The film detail overlay - opened by clicking a poster tile in the browse
 * grid (catalogue.js calls openDetail(id)). Everything about viewing and
 * editing ONE existing film lives in this file: read-only view, the
 * several small "edit this one thing" screens (details, refresh-from-TMDB,
 * delete), and managing that film's editions.
 *
 * There's no framework here, so the pattern is simple but worth naming: one
 * module-level `currentFilm` variable holds the film currently shown, and
 * each "screen" is a function that replaces the whole panel's innerHTML
 * with a fresh block of HTML for that screen, then wires up event listeners
 * on the elements it just created. Changing something re-fetches or
 * locally updates `currentFilm` and calls renderView() again to redraw -
 * there's no partial/incremental update, the whole panel just re-renders.
 *
 * Only openDetail() and closeDetail() at the bottom are used by other
 * files; everything above them is private to this module.
 */

import { getFilm } from './api.js';
import { escapeHtml } from './dom.js';
import { createEditionFieldset } from './editions.js';
import { RATING_ICONS } from './rating-icons.js';

const BASE = '/api';

const overlay = document.getElementById('detail-overlay');
const panel = document.getElementById('detail-panel');

const CREW_LABELS = {
  directors: 'Director(s)',
  writers: 'Writer(s)',
  dop: 'Director(s) of Photography',
  producers: 'Producer(s)',
  editors: 'Editor(s)',
  composers: 'Composer(s)',
  production_design: 'Production Design',
  grips: 'Grip(s)',
  miscellaneous: 'Other Crew',
};

// The film currently shown in the overlay, or null when it's closed. Every
// render function below reads from this instead of being passed the film
// directly, since several actions (edit, refresh, delete an edition) need
// to re-render after changing it.
let currentFilm = null;

// --------------------------------------------------------------
// API calls: this file's own fetch() wrappers for film/edition/watchlist
// endpoints (see api.js for the handful of calls shared with other files)
// --------------------------------------------------------------

async function patchFilm(id, body) {
  const response = await fetch(`${BASE}/films/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `Update failed (${response.status})`);
  }
  return response.json();
}

async function fetchRefreshPreview(id) {
  const response = await fetch(`${BASE}/films/${id}/refresh/preview`);
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `Refresh failed (${response.status})`);
  }
  return response.json();
}

async function confirmRefresh(id) {
  const response = await fetch(`${BASE}/films/${id}/refresh/confirm`, { method: 'POST' });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `Refresh failed (${response.status})`);
  }
  return response.json();
}

async function deleteFilmApi(id) {
  const response = await fetch(`${BASE}/films/${id}`, { method: 'DELETE' });
  if (!response.ok && response.status !== 204) throw new Error(`Delete failed (${response.status})`);
}

async function createEditionApi(filmId, body) {
  const response = await fetch(`${BASE}/films/${filmId}/editions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `Could not add edition (${response.status})`);
  }
  return response.json();
}

async function patchEditionApi(filmId, editionId, body) {
  const response = await fetch(`${BASE}/films/${filmId}/editions/${editionId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `Could not update edition (${response.status})`);
  }
  return response.json();
}

async function deleteEditionApi(filmId, editionId) {
  const response = await fetch(`${BASE}/films/${filmId}/editions/${editionId}`, { method: 'DELETE' });
  if (!response.ok && response.status !== 204) throw new Error(`Could not delete edition (${response.status})`);
}

async function watchlistActionApi(filmId, action) {
  const response = await fetch(`${BASE}/films/${filmId}/watchlist/${action}`, { method: 'POST' });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `Could not update watchlist status (${response.status})`);
  }
  return response.status === 204 ? null : response.json();
}

function notifyCollectionChanged() {
  window.dispatchEvent(new CustomEvent('film-collection-changed'));
}

// --------------------------------------------------------------
// Read-mode rendering helpers
// --------------------------------------------------------------
// Small functions that each turn one piece of film data into an HTML
// string, used by renderView() below to build the main read-only panel.

function renderRatings(film) {
  const parts = [
    film.rating_combined !== null ? `<span class="rating-pill">Combined ${film.rating_combined.toFixed(1)}</span>` : '',
    film.rating_user !== null ? `<span class="rating-pill">My Rating ${film.rating_user.toFixed(1)}</span>` : '',
    film.rating_imdb !== null ? `<span class="rating-pill">${RATING_ICONS.imdb}${film.rating_imdb}</span>` : '',
    film.rating_rotten_tomatoes !== null ? `<span class="rating-pill">${RATING_ICONS.rotten_tomatoes}${film.rating_rotten_tomatoes}%</span>` : '',
    film.rating_letterboxd !== null ? `<span class="rating-pill">${RATING_ICONS.letterboxd}${film.rating_letterboxd}</span>` : '',
    film.rating_tmdb !== null ? `<span class="rating-pill">${RATING_ICONS.tmdb}${film.rating_tmdb}</span>` : '',
  ].join('');

  return parts ? `<div class="ratings">${parts}</div>` : '';
}

function renderCast(cast) {
  if (!cast.length) return '<p class="muted">No cast recorded.</p>';

  const items = cast
    .map((c) => {
      const character = c.character ? ` as ${escapeHtml(c.character)}` : '';
      return `<li><strong>${escapeHtml(c.actor)}</strong>${character}</li>`;
    })
    .join('');

  return `<ul class="cast-list">${items}</ul>`;
}

function renderCrew(crew) {
  const lines = Object.entries(CREW_LABELS)
    .filter(([key]) => crew[key] && crew[key].length)
    .map(([key, label]) => `<p><strong>${label}:</strong> ${crew[key].map(escapeHtml).join(', ')}</p>`);

  return lines.length ? lines.join('') : '<p class="muted">No crew recorded.</p>';
}

function renderCuts(cuts) {
  if (!cuts.length) return '';

  return cuts
    .map((cut) => {
      const lines = [`<p class="cut-name"><strong>${escapeHtml(cut.name)}</strong></p>`];
      if (cut.runtime) lines.push(`<p>Runtime: ${cut.runtime} min</p>`);
      if (cut.bbfc) lines.push(`<p>BBFC: ${escapeHtml(cut.bbfc)}</p>`);
      return lines.join('');
    })
    .join('');
}

function renderSynopsis(overview) {
  if (!overview) return '';
  return `<h3>Synopsis</h3><p class="synopsis">${escapeHtml(overview)}</p>`;
}

function renderField(label, value) {
  return value ? `<p><strong>${label}:</strong> ${escapeHtml(value)}</p>` : '';
}

function renderEditionsReadOnly(editions) {
  if (!editions.length) return '<p class="muted">No physical editions recorded.</p>';

  return editions
    .map((edition) => {
      const heading = edition.edition_name
        ? `${escapeHtml(edition.format)} — ${escapeHtml(edition.edition_name)}`
        : escapeHtml(edition.format);

      return `
        <div class="edition-card" data-edition-id="${edition.id}">
          <div class="edition-card-header">
            <h4>${heading}</h4>
            <div class="edition-card-actions">
              <button type="button" class="edit-edition-btn small-btn" data-edition-id="${edition.id}">Edit</button>
              <button type="button" class="delete-edition-btn small-btn danger" data-edition-id="${edition.id}">Delete</button>
            </div>
          </div>
          ${edition.cuts.length ? `<p><strong>Cut(s):</strong> ${edition.cuts.map(escapeHtml).join(', ')}</p>` : ''}
          ${renderField('Packaging', edition.packaging)}
          ${renderField('Aspect Ratio', edition.aspect_ratio)}
          ${edition.sound.length ? `<p><strong>Sound:</strong> ${edition.sound.map(escapeHtml).join(', ')}</p>` : ''}
          ${renderField('Region', edition.region)}
          ${edition.discs ? `<p><strong>Discs:</strong> ${edition.discs}</p>` : ''}
          ${edition.release_year ? `<p><strong>Edition Release Year:</strong> ${edition.release_year}</p>` : ''}
          ${renderField('Publisher', edition.publisher)}
          ${renderField('Location', edition.location)}
          ${edition.extras.length ? `<p><strong>Extras:</strong> ${edition.extras.map(escapeHtml).join(', ')}</p>` : ''}
        </div>
      `;
    })
    .join('');
}

// --------------------------------------------------------------
// View mode: the main read-only screen shown when a film is opened
// --------------------------------------------------------------

function renderView() {
  const film = currentFilm;
  const yearSuffix = film.year ? ` (${film.year})` : '';
  const posterSrc = film.poster_url ? escapeHtml(film.poster_url) : '/posters/missing.jpg';

  const watchlistBanner = film.is_watchlist
    ? `
      <div class="watchlist-banner">
        <span>On your wishlist - not yet in the collection</span>
        <div class="detail-toolbar">
          <button type="button" id="watchlist-seen-btn" class="watchlist-action-btn">I've Seen It</button>
          <button type="button" id="watchlist-bought-btn" class="watchlist-action-btn">I've Bought It</button>
        </div>
      </div>
    `
    : '';

  const watchedToggleBtn = film.is_watchlist
    ? ''
    : `<button type="button" id="watched-toggle-btn" class="secondary-btn watched-toggle ${film.watched ? 'is-watched' : ''}">${film.watched ? '✓ Watched' : 'Mark Watched'}</button>`;

  const collectionSection = film.is_watchlist
    ? ''
    : `
      <h3>Collection</h3>
      <div id="editions-list">${renderEditionsReadOnly(film.editions)}</div>
      <button type="button" id="add-edition-btn" class="secondary-btn">+ Add Edition</button>
      <div id="add-edition-form"></div>
    `;

  panel.innerHTML = `
    <button id="detail-close" type="button" class="detail-close" aria-label="Close">&times;</button>
    <div class="detail-body">
      <div class="detail-poster-frame">
        <img class="detail-poster" src="${posterSrc}" alt="${escapeHtml(film.title)}">
      </div>
      <div class="detail-info">
        <h2>${escapeHtml(film.title)}${yearSuffix}</h2>
        ${film.genres.length ? `<p class="muted">${film.genres.map(escapeHtml).join(', ')}</p>` : ''}
        ${renderRatings(film)}

        ${watchlistBanner}

        <div class="detail-toolbar">
          ${watchedToggleBtn}
          <button type="button" id="edit-btn" class="secondary-btn">Edit Details</button>
          <button type="button" id="refresh-btn" class="secondary-btn" ${film.tmdb_id ? '' : 'disabled'}>Refresh from TMDB</button>
          <button type="button" id="delete-film-btn" class="danger-btn">Delete Film</button>
        </div>
        <p id="action-error" class="error-state"></p>

        ${renderSynopsis(film.overview)}

        <h3>Runtime &amp; Classification</h3>
        ${renderCuts(film.cuts) || '<p class="muted">Not recorded.</p>'}

        <h3>Cast</h3>
        ${renderCast(film.cast)}

        <h3>Crew</h3>
        ${renderCrew(film.crew)}

        ${collectionSection}

        ${film.notes ? `<h3>Notes</h3><p class="notes">${escapeHtml(film.notes)}</p>` : ''}
      </div>
    </div>
  `;

  document.getElementById('detail-close').addEventListener('click', closeDetail);
  document.getElementById('edit-btn').addEventListener('click', renderEditForm);
  document.getElementById('refresh-btn').addEventListener('click', handleRefreshClick);
  document.getElementById('delete-film-btn').addEventListener('click', handleDeleteClick);

  const watchedToggle = document.getElementById('watched-toggle-btn');
  if (watchedToggle) watchedToggle.addEventListener('click', handleWatchedToggle);

  const seenBtn = document.getElementById('watchlist-seen-btn');
  if (seenBtn) seenBtn.addEventListener('click', handleWatchlistSeen);

  const boughtBtn = document.getElementById('watchlist-bought-btn');
  if (boughtBtn) boughtBtn.addEventListener('click', () => handleWatchlistPromote('mark-bought'));

  const addEditionBtn = document.getElementById('add-edition-btn');
  if (addEditionBtn) addEditionBtn.addEventListener('click', showAddEditionForm);

  panel.querySelectorAll('.edit-edition-btn').forEach((btn) => {
    btn.addEventListener('click', () => showEditEditionForm(Number(btn.dataset.editionId)));
  });
  panel.querySelectorAll('.delete-edition-btn').forEach((btn) => {
    btn.addEventListener('click', () => handleDeleteEdition(Number(btn.dataset.editionId)));
  });
}

async function handleWatchedToggle() {
  showActionError('');

  try {
    currentFilm = await patchFilm(currentFilm.id, { watched: !currentFilm.watched });
    notifyCollectionChanged();
    renderView();
  } catch (error) {
    showActionError(error.message);
  }
}

async function handleWatchlistPromote(action) {
  showActionError('');

  try {
    currentFilm = await watchlistActionApi(currentFilm.id, action);
    notifyCollectionChanged();
    renderView();
  } catch (error) {
    showActionError(error.message);
  }
}

async function handleWatchlistSeen() {
  showActionError('');
  const title = currentFilm.title;

  try {
    // Seen it (without owning a copy) only removes it from the watchlist -
    // it is not added to the collection.
    await watchlistActionApi(currentFilm.id, 'mark-seen');
    notifyCollectionChanged();
    panel.innerHTML = `<div class="deleted-message"><p>✓ "${escapeHtml(title)}" removed from wishlist</p></div>`;
    setTimeout(closeDetail, 1400);
  } catch (error) {
    showActionError(error.message);
  }
}

function showActionError(message) {
  const el = document.getElementById('action-error');
  if (el) el.textContent = message;
}

// --------------------------------------------------------------
// Edit mode: a form for the film's own editable fields
// --------------------------------------------------------------
// This is NOT for editions - see "Edition management" further down for those.

function renderEditForm() {
  const film = currentFilm;

  panel.innerHTML = `
    <button id="detail-close" type="button" class="detail-close" aria-label="Close">&times;</button>
    <div class="detail-info edit-form">
      <h2>Edit ${escapeHtml(film.title)}</h2>

      <label class="checkbox-row"><input type="checkbox" id="edit-watched" ${film.watched ? 'checked' : ''}> Watched</label>

      <label>My Rating (0–10)
        <input type="number" id="edit-rating-user" min="0" max="10" step="0.1" value="${film.rating_user ?? ''}">
      </label>

      <label>Letterboxd Rating (0–5)
        <input type="number" id="edit-rating-letterboxd" min="0" max="5" step="0.1" value="${film.rating_letterboxd ?? ''}">
      </label>

      <label>Date Added
        <input type="date" id="edit-date-added" value="${film.date_added ? film.date_added.slice(0, 10) : ''}">
      </label>

      <label>Notes
        <textarea id="edit-notes" rows="4">${escapeHtml(film.notes ?? '')}</textarea>
      </label>

      <div class="form-actions">
        <button type="button" id="save-edit-btn">Save</button>
        <button type="button" id="cancel-edit-btn" class="secondary-btn">Cancel</button>
        <span id="edit-error" class="error-state"></span>
      </div>
    </div>
  `;

  document.getElementById('detail-close').addEventListener('click', closeDetail);
  document.getElementById('cancel-edit-btn').addEventListener('click', renderView);

  document.getElementById('save-edit-btn').addEventListener('click', async () => {
    const errorEl = document.getElementById('edit-error');
    errorEl.textContent = '';

    const ratingUserRaw = document.getElementById('edit-rating-user').value;
    const ratingLetterboxdRaw = document.getElementById('edit-rating-letterboxd').value;
    const dateAddedRaw = document.getElementById('edit-date-added').value;

    const body = {
      watched: document.getElementById('edit-watched').checked,
      notes: document.getElementById('edit-notes').value,
      rating_user: ratingUserRaw === '' ? null : Number(ratingUserRaw),
      rating_letterboxd: ratingLetterboxdRaw === '' ? null : Number(ratingLetterboxdRaw),
      date_added: dateAddedRaw || null,
    };

    try {
      currentFilm = await patchFilm(currentFilm.id, body);
      notifyCollectionChanged();
      renderView();
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });
}

// --------------------------------------------------------------
// Refresh from TMDB (preview -> confirm)
// --------------------------------------------------------------

async function handleRefreshClick() {
  showActionError('');

  let preview;
  try {
    preview = await fetchRefreshPreview(currentFilm.id);
  } catch (error) {
    showActionError(error.message);
    return;
  }

  panel.innerHTML = `
    <button id="detail-close" type="button" class="detail-close" aria-label="Close">&times;</button>
    <div class="detail-info">
      <h2>Refresh "${escapeHtml(preview.title)}" from TMDB?</h2>
      <p class="muted">This updates title, year, genres, ratings, cast, and crew from TMDB/OMDb. Your watched status, notes, my rating, Letterboxd rating, and physical editions are kept as-is. A BBFC rating is only filled in where currently blank.</p>
      ${renderRatings(preview)}
      ${preview.genres.length ? `<p class="muted">${preview.genres.map(escapeHtml).join(', ')}</p>` : ''}
      <div class="form-actions">
        <button type="button" id="confirm-refresh-btn">Confirm Refresh</button>
        <button type="button" id="cancel-refresh-btn" class="secondary-btn">Cancel</button>
        <span id="refresh-error" class="error-state"></span>
      </div>
    </div>
  `;

  document.getElementById('detail-close').addEventListener('click', closeDetail);
  document.getElementById('cancel-refresh-btn').addEventListener('click', renderView);

  document.getElementById('confirm-refresh-btn').addEventListener('click', async () => {
    const errorEl = document.getElementById('refresh-error');
    errorEl.textContent = '';

    try {
      currentFilm = await confirmRefresh(currentFilm.id);
      notifyCollectionChanged();
      renderView();
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });
}

// --------------------------------------------------------------
// Delete film
// --------------------------------------------------------------

function handleDeleteClick() {
  const film = currentFilm;

  panel.innerHTML = `
    <button id="detail-close" type="button" class="detail-close" aria-label="Close">&times;</button>
    <div class="detail-info">
      <h2>Delete "${escapeHtml(film.title)}"?</h2>
      <p class="muted">This permanently removes the film and all its collection data.</p>
      <p>Type <strong>${escapeHtml(film.title)}</strong> to confirm:</p>
      <input type="text" id="delete-confirm-input" class="delete-confirm-input" placeholder="Type the title here" autocomplete="off">
      <div class="form-actions">
        <button type="button" id="confirm-delete-btn" class="danger-btn" disabled>Delete Permanently</button>
        <button type="button" id="cancel-delete-btn" class="secondary-btn">Cancel</button>
        <span id="delete-error" class="error-state"></span>
      </div>
    </div>
  `;

  document.getElementById('detail-close').addEventListener('click', closeDetail);
  document.getElementById('cancel-delete-btn').addEventListener('click', renderView);

  const input = document.getElementById('delete-confirm-input');
  const confirmBtn = document.getElementById('confirm-delete-btn');

  input.addEventListener('input', () => {
    confirmBtn.disabled = input.value.trim() !== film.title;
  });

  confirmBtn.addEventListener('click', async () => {
    if (confirmBtn.disabled) return;

    const errorEl = document.getElementById('delete-error');
    errorEl.textContent = '';

    try {
      await deleteFilmApi(film.id);
      notifyCollectionChanged();
      showDeletedMessage(film.title);
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });
}

function showDeletedMessage(title) {
  panel.innerHTML = `
    <div class="deleted-message">
      <p>✓ "${escapeHtml(title)}" deleted</p>
    </div>
  `;

  setTimeout(closeDetail, 1400);
}

// --------------------------------------------------------------
// Edition management: add/edit/delete one physical disc
// --------------------------------------------------------------
// Each of these swaps just that one edition's card (or the "+ Add
// Edition" button) for a form, rather than re-rendering the whole panel
// like the screens above - editing one edition shouldn't scroll the user
// back to the top of a long detail panel.

function showAddEditionForm() {
  const container = document.getElementById('add-edition-form');
  if (!container) return;

  const { element, collect } = createEditionFieldset(currentFilm.cuts);

  const actions = document.createElement('div');
  actions.className = 'form-actions';
  actions.innerHTML = `
    <button type="button" id="save-new-edition-btn">Save Edition</button>
    <button type="button" id="cancel-new-edition-btn" class="secondary-btn">Cancel</button>
    <span id="new-edition-error" class="error-state"></span>
  `;

  container.innerHTML = '';
  container.append(element, actions);

  document.getElementById('add-edition-btn').hidden = true;
  document.getElementById('cancel-new-edition-btn').addEventListener('click', () => {
    container.innerHTML = '';
    document.getElementById('add-edition-btn').hidden = false;
  });

  document.getElementById('save-new-edition-btn').addEventListener('click', async () => {
    const errorEl = document.getElementById('new-edition-error');
    errorEl.textContent = '';

    try {
      const result = await createEditionApi(currentFilm.id, collect());
      if (result.duplicate) {
        errorEl.textContent = 'Note: a matching edition already existed - added anyway.';
      }
      currentFilm = await getFilm(currentFilm.id);
      notifyCollectionChanged();
      renderView();
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });
}

function showEditEditionForm(editionId) {
  const existing = currentFilm.editions.find((e) => e.id === editionId);
  if (!existing) return;

  const card = panel.querySelector(`.edition-card[data-edition-id="${editionId}"]`);
  if (!card) return;

  const { element, collect } = createEditionFieldset(currentFilm.cuts, existing);

  const actions = document.createElement('div');
  actions.className = 'form-actions';
  actions.innerHTML = `
    <button type="button" class="save-edition-edit-btn">Save Changes</button>
    <button type="button" class="cancel-edition-edit-btn secondary-btn">Cancel</button>
    <span class="edition-edit-error error-state"></span>
  `;

  const wrapper = document.createElement('div');
  wrapper.append(element, actions);
  card.replaceWith(wrapper);

  wrapper.querySelector('.cancel-edition-edit-btn').addEventListener('click', renderView);

  wrapper.querySelector('.save-edition-edit-btn').addEventListener('click', async () => {
    const errorEl = wrapper.querySelector('.edition-edit-error');
    errorEl.textContent = '';

    try {
      await patchEditionApi(currentFilm.id, editionId, collect());
      currentFilm = await getFilm(currentFilm.id);
      notifyCollectionChanged();
      renderView();
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });
}

function handleDeleteEdition(editionId) {
  const card = panel.querySelector(`.edition-card[data-edition-id="${editionId}"]`);
  if (!card) return;

  const edition = currentFilm.editions.find((e) => e.id === editionId);
  const label = edition ? `${edition.format}${edition.edition_name ? ` — ${edition.edition_name}` : ''}` : 'this edition';

  const confirmBox = document.createElement('div');
  confirmBox.className = 'edition-card delete-confirm-card';
  confirmBox.innerHTML = `
    <p>Delete <strong>${escapeHtml(label)}</strong>? This cannot be undone.</p>
    <div class="form-actions">
      <button type="button" class="confirm-delete-edition-btn danger-btn">Delete Edition</button>
      <button type="button" class="cancel-delete-edition-btn secondary-btn">Cancel</button>
      <span class="edition-delete-error error-state"></span>
    </div>
  `;
  card.replaceWith(confirmBox);

  confirmBox.querySelector('.cancel-delete-edition-btn').addEventListener('click', renderView);

  confirmBox.querySelector('.confirm-delete-edition-btn').addEventListener('click', async () => {
    const errorEl = confirmBox.querySelector('.edition-delete-error');
    errorEl.textContent = '';

    try {
      await deleteEditionApi(currentFilm.id, editionId);
      currentFilm = await getFilm(currentFilm.id);
      notifyCollectionChanged();
      renderView();
    } catch (error) {
      errorEl.textContent = error.message;
    }
  });
}

// --------------------------------------------------------------
// Entry points: the only two things other files call on this module
// --------------------------------------------------------------

export async function openDetail(id) {
  overlay.hidden = false;
  panel.innerHTML = '<p class="muted">Loading…</p>';

  try {
    currentFilm = await getFilm(id);
    renderView();
  } catch (error) {
    panel.innerHTML = `<p class="error-state">${escapeHtml(error.message)}</p>`;
  }
}

export function closeDetail() {
  overlay.hidden = true;
  panel.innerHTML = '';
  currentFilm = null;
}

overlay.addEventListener('click', (event) => {
  if (event.target === overlay) closeDetail();
});

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !overlay.hidden) closeDetail();
});
