// Minimal service worker — enough to make the app installable as a PWA.
// Network-first pass-through; caching strategy comes later.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))
self.addEventListener('fetch', () => {})
