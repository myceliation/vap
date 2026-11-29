// Decay Atlas service worker: lets the installed site open with no connection.
// The page itself (and the guide) are kept in the "atlas-shell" cache and refreshed whenever the site is reachable.
// Map data goes into the "atlas-data" cache only when someone presses "Save for offline use"; once saved it is
// served from the phone or computer first. Street and satellite tiles from other servers are never stored in bulk.
const SHELL = 'atlas-shell-v2', DATA = 'atlas-data';
const SHELL_FILES = ['./', 'index.html', 'guide.html', 'spores.html', 'manifest.webmanifest', 'icon-180.png', 'icon-192.png',
  'icon-512.png', 'leaflet.min.js', 'release-key.asc'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(SHELL_FILES.map(u => c.add(u).catch(() => null)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('atlas-shell-') && k !== SHELL).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET') return;
  const u = new URL(r.url);
  // the page and guide: network first, so updates show at once; the saved copy when offline
  if (r.mode === 'navigate' || (u.origin === location.origin && u.pathname.startsWith(new URL('./', location).pathname) && /\.(html|webmanifest)$|\/$/.test(u.pathname))) {
    e.respondWith(fetch(r).then(res => { if (res.ok) { const c = res.clone(); caches.open(SHELL).then(s => s.put(r, c)) } return res })
      .catch(() => caches.match(r, { ignoreSearch: true }).then(m => m || caches.match('index.html'))));
    return;
  }
  // saved map data and the map library: saved copy first
  e.respondWith(caches.match(r).then(m => m || fetch(r)));
});
