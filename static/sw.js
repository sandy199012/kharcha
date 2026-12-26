// Kharcha service worker: caches app shell only. Data (/api/*) always comes live from the server.
const CACHE = "kharcha-shell-v2";
const SHELL = [
  "/static/logo.svg?v=2", "/static/icons/icon-192.png?v=2", "/static/icons/icon-512.png?v=2",
  "/static/fonts/anek-latin.woff2", "/static/fonts/anek-rupee.woff2", "/manifest.webmanifest",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  if (url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest") {
    e.respondWith(caches.match(e.request).then((r) => r || fetch(e.request)));
    return;
  }
  // Pages: network first, fall back to a simple offline message.
  if (e.request.mode === "navigate") {
    e.respondWith(fetch(e.request).catch(() => new Response(
      '<meta name="viewport" content="width=device-width,initial-scale=1"><div style="font-family:sans-serif;padding:40px;text-align:center"><h2>Internet nahi hai</h2><p>Connection aane par dobara khulega.</p></div>',
      { headers: { "Content-Type": "text/html; charset=utf-8" } })));
  }
});
