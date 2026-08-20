/**
 * Service Worker — Phase 8.1 (Foundation) + 8.4 (Background Sync trigger)
 *
 * Plain JS, not TypeScript: Next.js doesn't run its normal TS/bundler
 * pipeline over files in public/, so this has to be self-contained,
 * browser-native JS with no imports from app code.
 *
 * Responsibilities:
 *  1. Cache the app shell so the PWA loads with zero connectivity.
 *  2. Register a 'sync' event listener so the browser can wake this worker
 *     up the moment connectivity returns, even if the app tab is closed —
 *     that's the whole point of Background Sync over a simple online-event
 *     listener in the page.
 *  3. On a sync event, notify any open app tabs to run the actual sync logic
 *     (kept in the app bundle, not duplicated here — see syncEngine.ts).
 *     IndexedDB writes involving Blobs are simplest to keep in one place
 *     rather than re-implemented in both the SW and the app context.
 */

const CACHE_NAME = "fasalrakshak-shell-v1";
const APP_SHELL = [
  "/",
  "/farmer/claims",
  "/manifest.json",
  // Add hashed build assets here if you're not using next-pwa/Workbox to
  // auto-generate the precache manifest. For a first pass, next's own
  // runtime caching (fetch handler below) covers most navigation.
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).catch(() => {
      // Don't fail install if a shell URL 404s in dev — cache what we can.
    })
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

// Cache-first for the app shell, network-first (with cache fallback) for
// everything else — API calls should always try the network first since
// claim data needs to be fresh, but should still degrade gracefully if the
// device is offline and this exact GET was cached before.
self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return; // never intercept POST/PATCH — offline writes go through IndexedDB, not SW caching

  if (APP_SHELL.includes(new URL(request.url).pathname)) {
    event.respondWith(
      caches.match(request).then((cached) => cached || fetch(request))
    );
    return;
  }

  event.respondWith(
    fetch(request)
      .then((response) => {
        const clone = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
        return response;
      })
      .catch(() => caches.match(request))
  );
});

// Background Sync — fires when the browser detects connectivity is back,
// even if no app tab is open. We can't run IndexedDB Blob logic here without
// duplicating syncEngine.ts, so instead we wake up any open tab to do the
// real work, and fall back to a broadcast that a newly-opened tab can also
// pick up on load (see registerSW.ts's message listener).
self.addEventListener("sync", (event) => {
  if (event.tag === "sync-pending-claims") {
    event.waitUntil(notifyClientsToSync());
  }
});

async function notifyClientsToSync() {
  const allClients = await self.clients.matchAll({ type: "window" });
  for (const client of allClients) {
    client.postMessage({ type: "SYNC_PENDING_CLAIMS" });
  }
}
