// ==============================================================
// SW REGISTER — registers the service worker for PWA installability
// ==============================================================
// Registers sw.js (see that file for why it's intentionally a no-op) -
// loaded from index.html on every page view, purely so the browser will
// offer "Install app" / add-to-home-screen on a phone.
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/static/js/sw.js');
}
