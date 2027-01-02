/**
 * Service Worker Registration — Phase 8.1
 *
 * Call registerOfflineSupport() once, early in app lifecycle — e.g. in a
 * top-level layout's client-side effect (`app/layout.tsx` or a small
 * <OfflineProvider> wrapper component). Sets up:
 *   1. Service worker registration (sw.js, from public/).
 *   2. Background Sync registration, so a sync fires automatically on
 *      reconnect even if the tab isn't focused.
 *   3. A message listener so sw.js can wake this tab to run the actual
 *      sync (which needs IndexedDB + fetch with FormData/Blobs — kept in
 *      syncEngine.ts, imported here rather than duplicated in the SW file).
 *
 * Not every browser supports Background Sync (notably Safari/iOS). The
 * onOnline() fallback below covers those cases with a plain 'online' event
 * listener — less immediate (only fires while the tab is open) but works
 * everywhere.
 */
import { syncPendingClaims } from "./syncEngine";

const SYNC_TAG = "sync-pending-claims";

export async function registerOfflineSupport(): Promise<void> {
  if (typeof window === "undefined" || !("serviceWorker" in navigator)) {
    return; // SSR pass or unsupported browser — no-op, not an error
  }

  try {
    const registration = await navigator.serviceWorker.register("/sw.js");

    // Background Sync — preferred path where supported.
    if ("sync" in registration) {
      try {
        // @ts-expect-error — SyncManager isn't in the default TS lib yet
        await registration.sync.register(SYNC_TAG);
      } catch {
        // Registration can fail (e.g. permission denied) — the online-event
        // fallback below still covers us.
      }
    }
  } catch (err) {
    console.error("Service worker registration failed:", err);
  }

  // Wake-up message from sw.js's background sync handler.
  navigator.serviceWorker.addEventListener("message", (event) => {
    if (event.data?.type === "SYNC_PENDING_CLAIMS") {
      void syncPendingClaims();
    }
  });

  // Fallback for browsers without Background Sync support, and a safety net
  // even where it IS supported (covers the case where the tab was already
  // open when connectivity returned, rather than opened fresh after).
  window.addEventListener("online", () => {
    void syncPendingClaims();
  });

  // The 'online' event does not fire when only the server was unreachable.
  window.setInterval(() => void syncPendingClaims(), 60_000);

  // Also attempt a sync on initial load in case claims were queued during a
  // previous offline session and the device is already back online.
  if (navigator.onLine) {
    void syncPendingClaims();
  }
}
