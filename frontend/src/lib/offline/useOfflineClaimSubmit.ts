import { farmerId } from "../session";
/**
 * useOfflineClaimSubmit — Phase 8.3
 *
 * Drop-in hook for the Farmer PWA's claim-submission form. Wraps the
 * decision of "submit directly to the API" vs "save to IndexedDB and sync
 * later" so the form component itself doesn't need to know about
 * connectivity state.
 *
 * INTEGRATION NOTE: this hook doesn't know your form's exact field layout —
 * it exposes one `submitClaim()` function that takes the same shape of data
 * your form already collects (matching the backend's multipart fields) plus
 * the photo Blob. Wire your existing submit handler to call this instead of
 * calling `fetch('/api/reports/submit')` directly.
 *
 * Behavior:
 *   - If online: tries the direct API call first (fastest path, no
 *     IndexedDB round-trip). If that fails for a network-y reason (not a
 *     validation 4xx), falls back to offline queueing rather than losing
 *     the farmer's photo and form data.
 *   - If offline: saves straight to IndexedDB, returns immediately with
 *     status 'queued'.
 */
import { useCallback, useState } from "react";
import { generateLocalId, saveOfflineClaim } from "./db";
import { syncPendingClaims } from "./syncEngine";

export interface ClaimSubmitInput {
  cropType: string;
  incidentType: string;
  village: string;
  district: string;
  state: string;
  lat: number;
  lng: number;
  incidentTime: string; // ISO-8601
  description: string;
  draftId?: string | null;
  photo: Blob;
  photoName: string;
}

export type SubmitOutcome =
  | { status: "submitted"; serverReportId: string }
  | { status: "queued"; localId: string }
  | { status: "error"; message: string };

function buildFormData(input: ClaimSubmitInput): FormData {
  const form = new FormData();
  form.set("crop_type", input.cropType);
  form.set("incident_type", input.incidentType);
  form.set("village", input.village);
  form.set("district", input.district);
  form.set("state", input.state);
  form.set("lat", String(input.lat));
  form.set("lng", String(input.lng));
  form.set("incident_time", input.incidentTime);
  form.set("description", input.description);
  if (input.draftId) form.set("draft_id", input.draftId);
  form.set("file", input.photo, input.photoName || "evidence.jpg");
  return form;
}

async function queueOffline(input: ClaimSubmitInput): Promise<SubmitOutcome> {
  const localId = generateLocalId();
  const owner = farmerId();
  if (!owner) throw new Error("Sign in as a farmer");
  await saveOfflineClaim({
    owner,
    localId,
    draftId: input.draftId ?? null,
    cropType: input.cropType,
    incidentType: input.incidentType,
    village: input.village,
    district: input.district,
    state: input.state,
    lat: input.lat,
    lng: input.lng,
    incidentTime: input.incidentTime,
    description: input.description,
    photo: input.photo,
    photoName: input.photoName,
    photoType: input.photo.type,
    createdAt: new Date().toISOString(),
  });
  return { status: "queued", localId };
}

export function useOfflineClaimSubmit() {
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submitClaim = useCallback(
    async (input: ClaimSubmitInput): Promise<SubmitOutcome> => {
      setIsSubmitting(true);
      try {
        const isOnline = typeof navigator === "undefined" || navigator.onLine;

        if (!isOnline) {
          return await queueOffline(input);
        }

        try {
          const response = await fetch("/api/reports/submit", {
            method: "POST",
            body: buildFormData(input),
            credentials: "include",
          });

          if (response.ok) {
            const body = await response.json();
            const serverReportId: string =
              body?.data?.report_id ?? body?.data?.id ?? body?.report_id ?? "";
            return { status: "submitted", serverReportId };
          }

          if (response.status >= 400 && response.status < 500) {
            // Validation/auth error — retrying offline won't fix this, and
            // silently queueing a claim the server will just reject again
            // would hide the real problem from the farmer.
            const body = await response.text().catch(() => "");
            return {
              status: "error",
              message: `Submission rejected (${response.status}): ${body.slice(0, 200)}`,
            };
          }

          // 5xx — treat as a connectivity-class failure, queue for retry.
          return await queueOffline(input);
        } catch {
          // fetch() threw — genuine network failure even though
          // navigator.onLine said we were online (happens on flaky rural
          // connections). Queue rather than lose the submission.
          return await queueOffline(input);
        }
      } finally {
        setIsSubmitting(false);
        // Opportunistically kick a sync in case this submission succeeded
        // and there happen to be older queued claims waiting too.
        void syncPendingClaims();
      }
    },
    []
  );

  return { submitClaim, isSubmitting };
}
