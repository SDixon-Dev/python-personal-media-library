const BASE = '/api';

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

async function requestJson(url) {
  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`Request failed (${response.status}): ${url}`);
  }

  return response.json();
}

export function listFilms(params) {
  return requestJson(`${BASE}/films?${buildQuery(params)}`);
}

export function getFilters(watchlist = false) {
  return requestJson(`${BASE}/films/filters?${buildQuery({ watchlist })}`);
}

export function getFilm(id) {
  return requestJson(`${BASE}/films/${id}`);
}

async function post(url) {
  const response = await fetch(url, { method: 'POST' });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status}): ${url}`);
  }

  return response.status === 204 ? null : response.json();
}

// Removes the film from the watchlist entirely - does NOT add it to the collection.
export function markWatchlistSeen(id) {
  return post(`${BASE}/films/${id}/watchlist/mark-seen`);
}

// Promotes the film into the collection (they now own a copy).
export function markWatchlistBought(id) {
  return post(`${BASE}/films/${id}/watchlist/mark-bought`);
}
