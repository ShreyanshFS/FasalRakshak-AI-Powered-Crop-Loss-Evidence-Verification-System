import { API_BASE, accessToken } from "../session";
/**
 * Background Sync Engine — Phase 8.4
 *
 * Reads pending/failed claims from IndexedDB (db.ts) and uploads each to
 * POST /api/reports/submit as multipart FormData, matching the backend's
 * exact field names (backend/app/api/reports.py::submit_loss_report):
 *   crop_type, incident_type, village, district, state, lat, lng,
 *   incident_time, description, draft_id (optional), file.
 *
 * Called from three places (all wired in registerSW.ts, 8.1):
 *   1. On 'online' browser event.
 *   2. On page load, if already online.
 *   3. When the service worker wakes the tab via a Background Sync message.
 *
 * Only one sync runs at a time, across tabs where the browser supports Web Locks.
 *
 * Every claim ends a run in one of three states:
 *   - Sent: removed from the device.
 *   - Not sent yet (no network, server busy, signed out): tried again on the next trigger.
 *   - Rejected by the server (4xx): kept, with the reason, until the farmer retries or
 *     discards it. Resending it automatically would only waste their data.
 */
import {
  type OfflineClaim,
  deleteOfflineClaim,
  getPendingOfflineClaims,
  updateClaimStatus,
} from "./db";

const SUBMIT_URL = API_BASE + "/reports/submit";
const ATTEMPTS_PER_RUN = 3;
const BACKOFF_BASE_MS = 2000;

class Rejected extends Error {}
class SignInNeeded extends Error {}

let syncInFlight = false;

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
  form.set("report_id", claim.localId);
  form.set("file", claim.photo, claim.photoName || "evidence.jpg");
  return form;
}

/** Resolves once the server has the claim. Any plain Error is worth retrying. */
async function uploadClaim(claim: OfflineClaim): Promise<void> {
  const token = await accessToken(claim.owner).catch((err) => {
    // A failed fetch is a network problem. Anything else means the session has ended.
    throw err instanceof TypeError ? err : new SignInNeeded("Sign in again to send this claim.");
  });
  const response = await fetch(SUBMIT_URL, {
    method: "POST",
    body: buildFormData(claim),
    headers: { Authorization: `Bearer ${token}` },
  });
  if (response.ok) return;
  if (response.status === 401) throw new SignInNeeded("Sign in again to send this claim.");
  if (response.status === 404 && claim.draftId) {
    throw new Rejected("This weather alert was already confirmed or no longer exists.");
  }
  if (response.status >= 400 && response.status < 500 && response.status !== 429) {
    throw new Rejected(await errorMessage(response));
  }
  throw new Error("The server is busy.");
}

/** FastAPI sends { detail: string } for our own errors and a list for invalid fields. */
export async function errorMessage(response: Response): Promise<string> {
  const body = await response.json().catch(() => null);
  return typeof body?.detail === "string"
    ? body.detail
    : `The server did not accept this claim (${response.status}).`;
}

/** Returns false if there is no point trying the remaining claims now. */
async function syncOneClaim(claim: OfflineClaim): Promise<boolean> {
  await updateClaimStatus(claim.localId, { syncStatus: "syncing", rejected: false });
  for (let attempt = 1; ; attempt += 1) {
    try {
      await uploadClaim(claim);
      await deleteOfflineClaim(claim.localId);
      return true;
    } catch (err) {
      const syncAttempts = claim.syncAttempts + attempt;
      if (err instanceof Rejected) {
        await updateClaimStatus(claim.localId, {
          syncStatus: "failed", syncAttempts, rejected: true, lastError: err.message,
        });
        return true;
      }
      if (err instanceof SignInNeeded || attempt >= ATTEMPTS_PER_RUN || !navigator.onLine) {
        await updateClaimStatus(claim.localId, {
          syncStatus: "pending",
          syncAttempts,
          lastError: err instanceof SignInNeeded
            ? err.message
            : "Could not reach the server. It will be sent automatically later.",
        });
        return false;
      }
      await sleep(BACKOFF_BASE_MS * 2 ** (attempt - 1));
    }
  }
}

async function run(includeRejected: boolean): Promise<void> {
  // One at a time: on a slow rural connection, parallel photo uploads are more
  // likely to all time out than to finish faster.
  for (const claim of await getPendingOfflineClaims()) {
    if (claim.rejected && !includeRejected) continue;
    if (!(await syncOneClaim(claim))) return;
  }
}

export async function syncPendingClaims({ includeRejected = false } = {}): Promise<void> {
  if (syncInFlight || !navigator.onLine) return;
  syncInFlight = true;
  try {
    if ("locks" in navigator) {
      await navigator.locks.request("fasalrakshak-sync", { ifAvailable: true }, async (lock) => {
        if (lock) await run(includeRejected);
      });
    } else {
      await run(includeRejected);
    }
  } finally {
    syncInFlight = false;
  }
}
