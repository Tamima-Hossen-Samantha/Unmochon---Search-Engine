// The installed app: every page and answer comes fresh from the server; only this message is kept, for when it cannot be reached.
const KEPT = "unmochon-2", FILES = ["/static/offline.html", "/logo/app_192.png"];
self.addEventListener("install", event => { event.waitUntil(caches.open(KEPT).then(kept => kept.addAll(FILES)).then(() => self.skipWaiting())); });
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(names => Promise.all(names.filter(n => n !== KEPT).map(n => caches.delete(n)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  const {request} = event, away = path => fetch(request).then(r => r.status > 501 ? Promise.reject(new Error(r.status)) : r).catch(() => caches.match(path));
  if (request.mode === "navigate") event.respondWith(away(FILES[0]));
  else if (new URL(request.url).pathname === FILES[1]) event.respondWith(away(FILES[1]));
});
