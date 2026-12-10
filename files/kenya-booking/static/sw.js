/* Offline help for the live map.
 *
 * A driver on the road loses signal. This keeps the map page open, keeps the
 * map library, and keeps the tiles for the roads already looked at, so the page
 * still draws instead of showing the browser's "no internet" page.
 *
 * Only the map is cached. Prices, bookings and the team pages always come from
 * the server, because a stale price or a stale booking is worse than no page.
 */

const VERSION = "xt-map-v1";
const TILES = VERSION + "-tiles";
const MAX_TILES = 400;

const TILE_HOSTS = [
  "tile.openstreetmap.org",
  "a.tile.openstreetmap.org",
  "b.tile.openstreetmap.org",
  "c.tile.openstreetmap.org",
];

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys.filter((key) => key !== VERSION && key !== TILES).map((key) => caches.delete(key))
      );
      await self.clients.claim();
    })()
  );
});

async function cacheFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response && (response.ok || response.type === "opaque")) {
    await cache.put(request, response.clone());
    if (cacheName === TILES) await prune(cache);
  }
  return response;
}

async function prune(cache) {
  const keys = await cache.keys();
  if (keys.length <= MAX_TILES) return;
  // Oldest first: the roads the driver has already left behind.
  for (const key of keys.slice(0, keys.length - MAX_TILES)) {
    await cache.delete(key);
  }
}

async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request);
    if (response && response.ok) await cache.put(request, response.clone());
    return response;
  } catch (error) {
    const hit = await cache.match(request);
    if (hit) return hit;
    return new Response(
      "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>" +
        "<body style=\"font:16px/1.6 system-ui;padding:28px;background:#faf6ef;color:#23201b\">" +
        "<h1 style=\"font-size:20px\">No signal</h1>" +
        "<p>This page has not been opened on this phone yet, so there is nothing saved to show.</p>" +
        "<p>Move to where the signal is better and open the link again.</p></body>",
      { status: 200, headers: { "Content-Type": "text/html; charset=utf-8" } }
    );
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);

  // The map library and the map tiles: the same copy every time, so a road
  // already seen still draws with no signal.
  if (TILE_HOSTS.includes(url.hostname) || url.hostname === "unpkg.com") {
    event.respondWith(cacheFirst(request, TILES));
    return;
  }

  // The map page itself. The live position calls are never cached: a stale
  // position would be worse than none.
  if (
    url.origin === self.location.origin &&
    url.pathname.startsWith("/track/") &&
    !/\/(live|ping|confirm)$/.test(url.pathname)
  ) {
    event.respondWith(networkFirst(request, VERSION));
  }
});
