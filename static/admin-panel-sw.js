// Admin PWA worker: deliberately network-only; never cache private admin pages or user data.
self.addEventListener('install', event => { self.skipWaiting(); });
self.addEventListener('activate', event => { event.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || new URL(event.request.url).origin !== self.location.origin) return;
  // No caching for admin pages or responses: private account records must not persist offline.
});
