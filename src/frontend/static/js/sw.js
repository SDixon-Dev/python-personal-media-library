// ==============================================================
// SW — minimal no-op service worker, present only for installability
// ==============================================================
/*
 * Minimal service worker: exists only so Chrome considers the app
 * installable (a manifest + a registered service worker with a fetch
 * handler). Deliberately does NOT cache the app shell or API responses -
 * this remains a live, frequently-changing local app, not an offline-first
 * one, and stale cached JS/CSS during development would be more confusing
 * than a launch that's a beat slower. Every request just passes through.
 */
self.addEventListener('fetch', () => {});
