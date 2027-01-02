import { API_BASE, accessToken, farmerId } from "../session";
/**
 * useOfflineClaimSubmit — Phase 8.3
 *
 * Drop-in hook for the Farmer PWA's claim-submission form. Wraps the
 * decision of "submit directly to the API" vs "save to IndexedDB and sync
 * later" so the form component itself doesn't need to know about
 * connectivity state.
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
import { errorMessage, syncPendingClaims } from "./syncEngine";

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

function buildFormData(input: ClaimSubmitInput, id: string): FormData {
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
  form.set("report_id", id);
  form.set("file", input.photo, input.photoName || "evidence.jpg");
  return form;
}

async function queueOffline(input: ClaimSubmitInput, localId: string): Promise<SubmitOutcome> {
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
        // The same id is used for the direct attempt and for any later resend, so the
        // server can tell a repeat from a new claim if only its reply got lost.
        const id = generateLocalId();
        if (!navigator.onLine) return await queueOffline(input, id);

        let response: Response;
        try {
          response = await fetch(`${API_BASE}/reports/submit`, {
            method: "POST",
            body: buildFormData(input, id),
            headers: { Authorization: `Bearer ${await accessToken(farmerId() ?? undefined)}` },
          });
        } catch {
          // The connection dropped, or the session could not be renewed. Keep the claim.
          return await queueOffline(input, id);
        }

        if (response.ok) {
          const body = await response.json();
          return { status: "submitted", serverReportId: body.data.id };
        }
        if (response.status === 401 || response.status === 429 || response.status >= 500) {
          return await queueOffline(input, id);
        }
        // Sending it again would not help, so tell the farmer what is wrong.
        return { status: "error", message: await errorMessage(response) };
      } catch (err) {
        return {
          status: "error",
          message: err instanceof Error ? err.message : "Could not save the claim on this device.",
        };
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
