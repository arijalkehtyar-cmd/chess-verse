const CACHE = "arena-offline-v1";
const OFFLINE = "/static/offline.html";
const ASSETS = [OFFLINE, "/static/css/arena.css", "/static/icons/arena.svg"];

self.addEventListener("install", event => event.waitUntil(
    caches.open(CACHE).then(cache => cache.addAll(ASSETS))
));
self.addEventListener("activate", event => event.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("arena-offline-") && key !== CACHE)
        .map(key => caches.delete(key)))).then(() => self.clients.claim())
));
self.addEventListener("message", event => {
    if (event.data === "activate_update") self.skipWaiting();
});
self.addEventListener("fetch", event => {
    if (event.request.mode === "navigate") {
        event.respondWith(fetch(event.request).catch(() => caches.match(OFFLINE)));
        return;
    }
    const url = new URL(event.request.url);
    if (event.request.method === "GET" && url.origin === self.location.origin && ASSETS.includes(url.pathname)) {
        event.respondWith(fetch(event.request).catch(() => caches.match(url.pathname)));
    }
});
