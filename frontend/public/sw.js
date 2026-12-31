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

const CACHE_NAME = "fasalrakshak-shell-v2";
const APP_SHELL = [
  "/",
  "/farmer",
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
        keys.filter((key) => key.startsWith("fasalrakshak-shell-") && key !== CACHE_NAME).map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

// Never cache APIs, evidence, signed URLs or authenticated responses.
self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin ||
      url.search || request.headers.has("Authorization") || request.headers.has("RSC")) return;
  const shell = APP_SHELL.includes(url.pathname);
  if (!shell && !url.pathname.startsWith("/_next/static/")) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    const key = shell ? url.pathname : request;
    try {
      const response = await fetch(request);
      if (response.ok && !response.redirected && !/private|no-store/i.test(response.headers.get("Cache-Control") || "")) {
        await cache.put(key, response.clone());
      }
      return response;
    } catch (error) {
      const cached = await cache.match(key);
      if (cached) return cached;
      throw error;
    }
  })());
});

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
