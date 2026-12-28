// ==============================================================
// API — one function per backend endpoint the frontend calls
// ==============================================================
/*
 * Talks to OUR OWN backend (the FastAPI app under /api/...) - one function
 * per endpoint the frontend calls. Every other frontend file that needs
 * data from the server imports a function from here rather than calling
 * `fetch()` directly, so the URL and error-handling for each endpoint only
 * has to be written once.
 *
 * Note: search.js and detail.js each have a couple of their own small
 * inline fetch() calls for endpoints only they use (search/preview, TMDB
 * refresh) rather than adding them here too - if you're adding a new
 * endpoint call that's used from just one file, either approach is fine;
 * this file is for the ones several files share.
 */

const BASE = '/api';

// Turns a plain object of filter/sort values into a URL query string,
// e.g. { watched: true, genres: ['Action', 'Sci-Fi'] } becomes
// "watched=true&genres=Action&genres=Sci-Fi". Skips any key whose value is
// null/undefined/empty string, so an inactive filter simply isn't sent
// rather than being sent as the literal text "null".
function buildQuery(params) {
  const qs = new URLSearchParams();

  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '') continue;

    if (Array.isArray(value)) {
      for (const item of value) qs.append(key, item);
    } else {
      qs.set(key, value);
    }
  }

  return qs.toString();
}

// Shared by every read (GET) call below: fetch a URL, throw a plain Error
// with the HTTP status if it failed, otherwise return the parsed JSON body.
async function requestJson(url) {
  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`Request failed (${response.status}): ${url}`);
  }

  return response.json();
}

// --------------------------------------------------------------
// Browsing
// --------------------------------------------------------------

export function listFilms(params) {
  return requestJson(`${BASE}/films?${buildQuery(params)}`);
}

export function getFilters(watchlist = false) {
  return requestJson(`${BASE}/films/filters?${buildQuery({ watchlist })}`);
}

// Distinct packaging/aspect_ratio/region/publisher/sound values already
// used somewhere in the collection - populates the edition form's dropdowns.
export function getEditionFieldOptions() {
  return requestJson(`${BASE}/films/edition-options`);
}

export function getFilm(id) {
  return requestJson(`${BASE}/films/${id}`);
}

// --------------------------------------------------------------
// Watchlist actions
// --------------------------------------------------------------
// Shared by every write (POST) call below: same idea as requestJson(), but
// POST requests can return either a JSON error body (with `.detail`) or no
// body at all (204 No Content), so this handles both.
async function post(url) {
  const response = await fetch(url, { method: 'POST' });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status}): ${url}`);
  }

  return response.status === 204 ? null : response.json();
}

// Marks the film as seen; it stays on the watchlist until it's bought.
export function markWatchlistSeen(id) {
  return post(`${BASE}/films/${id}/watchlist/mark-seen`);
}

// Promotes the film into the collection (they now own a copy).
export function markWatchlistBought(id) {
  return post(`${BASE}/films/${id}/watchlist/mark-bought`);
}

// --------------------------------------------------------------
// Disc-packaging photo scan
// --------------------------------------------------------------

// OCRs a disc-case photo pair into best-effort edition fields. No
// Content-Type header - the browser sets the multipart boundary itself.
export async function scanEditionPhotos(frontFile, backFile) {
  const formData = new FormData();
  if (frontFile) formData.append('front', frontFile);
  if (backFile) formData.append('back', backFile);

  const response = await fetch(`${BASE}/scan/edition`, { method: 'POST', body: formData });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Scan failed (${response.status})`);
  }

  return response.json();
}
