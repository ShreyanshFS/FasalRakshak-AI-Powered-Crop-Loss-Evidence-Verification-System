import { uploadEvidence } from "../session";
/**
 * Background Sync Engine — Phase 8.4 (+ Phase E drone image, 2026-08-22)
 *
 * Reads pending/failed claims from IndexedDB (db.ts) and uploads each to
 * POST /api/reports/submit as multipart FormData, matching the backend's
 * exact field names (backend/app/api/reports.py::submit_loss_report):
 *   crop_type, incident_type, village, district, state, lat, lng,
 *   incident_time, description, draft_id (optional), file,
 *   drone_image (optional, Phase E).
 *
 * Called from three places (all wired in registerSW.ts, 8.1):
 *   1. On 'online' browser event.
 *   2. On page load, if already online.
 *   3. When the service worker wakes the tab via a Background Sync message.
 *
 * Concurrency note: multiple triggers can fire close together (e.g. the
 * 'online' event and an immediate SW wake-up). syncPendingClaims() guards
 * against overlapping runs with a simple in-memory flag — good enough for a
 * single-tab PWA; a cross-tab lock (Web Locks API) would be the next
 * hardening step if multi-tab usage becomes common.
 */
import {
  type OfflineClaim,
  deleteOfflineClaim,
  getPendingOfflineClaims,
  updateClaimStatus,
} from "./db";


const MAX_ATTEMPTS = 5;
// Exponential backoff base — attempt 1 waits ~2s, attempt 2 ~4s, etc. Capped
// below. This only delays *retries within a session*; a claim that fails
// stays 'failed' and gets picked up again next time sync is triggered
// (online event / new page load / next background sync wake-up), not on an
// internal timer that would keep the tab busy while backgrounded.
const BACKOFF_BASE_MS = 2000;
const BACKOFF_CAP_MS = 30_000;

let syncInFlight = false;

function backoffDelay(attempt: number): number {
  return Math.min(BACKOFF_BASE_MS * 2 ** attempt, BACKOFF_CAP_MS);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function buildFormData(claim: OfflineClaim): FormData {
  const form = new FormData();
  form.set("crop_type", claim.cropType);
  form.set("incident_type", claim.incidentType);
  form.set("village", claim.village);
  form.set("district", claim.district);
  form.set("state", claim.state);
  form.set("lat", String(claim.lat));
  form.set("lng", String(claim.lng));
  form.set("incident_time", claim.incidentTime);
  form.set("description", claim.description);
  if (claim.draftId) {
    form.set("draft_id", claim.draftId);
  }
  form.set("file", claim.photo, claim.photoName || "evidence.jpg");
  // Phase E — optional drone image, carried through from the original
  // offline capture (see db.ts's OfflineClaim.droneImage). Backend field
  // name must match useOfflineClaimSubmit.ts's online-path field name
  // ("drone_image") so both paths hit the same handler the same way.
  if (claim.droneImage) {
    form.set("drone_image", claim.droneImage, claim.droneImageName || "drone.jpg");
  }
  return form;
}

/**
 * Uploads a single claim. Returns true on success (caller should delete the
 * local copy), false on a retryable failure (network error, 5xx), and
 * throws only for genuinely unrecoverable cases the caller should surface
 * distinctly (e.g. 401 — the farmer's session expired and no retry will help).
 */
async function uploadClaim(claim: OfflineClaim): Promise<boolean> {
  const form = buildFormData(claim);
  form.set("submission_id", claim.localId);
  const response = await uploadEvidence(form, claim.ownerId);

  if (response.ok) {
    return true;
  }

  if (response.status === 401 || response.status === 403) {
    throw new Error(
      "Not authenticated — farmer needs to log in again before this claim can sync."
    );
  }

  if (response.status === 404 && claim.draftId) {
    // The referenced draft_id is gone (already confirmed elsewhere, or
    // expired). Don't retry forever on something that will never succeed —
    // surface it as a distinct, non-retryable failure.
    throw new Error(
      "Linked draft claim no longer exists — it may already have been confirmed."
    );
  }

  if (response.status >= 400 && response.status < 500) {
    // Other 4xx (e.g. validation error) — also not retryable without the
    // farmer changing something, but we still want it visible as 'failed'
    // rather than silently retried forever.
    const body = await response.text().catch(() => "");
    throw new Error(`Server rejected claim (${response.status}): ${body.slice(0, 200)}`);
  }

  // 5xx or network-layer issue — worth retrying.
  return false;
}

async function syncOneClaim(claim: OfflineClaim): Promise<void> {
  await updateClaimStatus(claim.localId, { syncStatus: "syncing" });

  let attempt = 0;
  while (attempt < MAX_ATTEMPTS) {
    try {
      const succeeded = await uploadClaim(claim);
      if (succeeded) {
        await deleteOfflineClaim(claim.localId);
        return;
      }
      // Retryable failure — back off and try again.
      attempt += 1;
      await updateClaimStatus(claim.localId, {
        syncStatus: "failed",
        syncAttempts: attempt,
        lastError: "Server temporarily unavailable — will retry.",
      });
      if (attempt < MAX_ATTEMPTS) {
        await sleep(backoffDelay(attempt));
      }
    } catch (err) {
      // Non-retryable — mark failed permanently (still visible to the
      // farmer in the sync status UI, 8.5, with the real reason).
      await updateClaimStatus(claim.localId, {
        syncStatus: "failed",
        syncAttempts: MAX_ATTEMPTS, // stop further auto-retries
        lastError: err instanceof Error ? err.message : "Unknown sync error.",
      });
      return;
    }
  }

  // Exhausted retries on retryable failures.
  await updateClaimStatus(claim.localId, {
    syncStatus: "failed",
    lastError: `Failed after ${MAX_ATTEMPTS} attempts. Will retry next time you're online.`,
  });
}

export async function syncPendingClaims(): Promise<void> {
  if (syncInFlight) return;
  if (typeof navigator !== "undefined" && !navigator.onLine) return;

  syncInFlight = true;
  try {
    const pending = await getPendingOfflineClaims();
    if (pending.length === 0) return;

    // Sequential, not Promise.all — on a real rural mobile connection,
    // parallel multipart photo uploads compete for the same thin pipe and
    // are more likely to all time out than to finish faster. One at a time
    // is slower in the best case but far more likely to actually succeed.
    for (const claim of pending) {
      await syncOneClaim(claim);
    }
  } finally {
    syncInFlight = false;
  }
}
