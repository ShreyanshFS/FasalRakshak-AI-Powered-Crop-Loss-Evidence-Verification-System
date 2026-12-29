"use client";
import { useText } from "@/app/providers";
/**
 * SyncStatusPanel — Phase 8.5
 *
 * Farmer-facing view of locally-queued claims: pending, syncing, or failed.
 * Drop into the "My Claims" page (frontend/src/app/farmer/claims/page.tsx)
 * above or below the existing "Pending Confirmation" section from 6.4 —
 * these are two different things: 6.4's section shows server-side weather
 * drafts awaiting farmer confirmation; this shows farmer-created claims
 * still sitting on-device, not yet reaching the server at all.
 *
 * Conflict-handling notes (the other half of 8.5):
 *   - Duplicate submission: prevented at the source, not resolved after the
 *     fact — useOfflineClaimSubmit (8.3) only queues a claim if the direct
 *     API attempt genuinely failed, and syncEngine (8.4) deletes the local
 *     copy immediately on a confirmed 200 response, so the same claim can't
 *     be queued and then also exist server-side under normal operation.
 *   - Stale draft_id: handled in syncEngine's uploadClaim() — a 404 on a
 *     referenced draft_id (already confirmed elsewhere, or expired) is
 *     surfaced as a distinct non-retryable failure with a clear message,
 *     rather than retried forever or silently dropped.
 *   - What this component adds on top: visibility + a manual retry action,
 *     since "will retry automatically" isn't reassuring on its own when a
 *     farmer is looking at a claim that's been stuck for a while.
 */

import { useCallback, useEffect, useState } from "react";
import { type OfflineClaim, getAllOfflineClaims, deleteOfflineClaim } from "@/lib/offline/db";
import { syncPendingClaims } from "@/lib/offline/syncEngine";

function statusLabel(status: OfflineClaim["syncStatus"]): string {
  switch (status) {
    case "pending":
      return "Waiting to sync";
    case "syncing":
      return "Syncing…";
    case "synced":
      return "Synced"; // transient — synced claims are deleted from the store shortly after
    case "failed":
      return "Sync failed";
    default:
      return status; // exhaustive guard — TS narrows OfflineClaim['syncStatus'] fully above
  }
}

function statusColor(status: OfflineClaim["syncStatus"]): string {
  switch (status) {
    case "pending":
      return "text-amber-600 bg-amber-50";
    case "syncing":
      return "text-blue-600 bg-blue-50";
    case "synced":
      return "text-green-600 bg-green-50";
    case "failed":
      return "text-red-600 bg-red-50";
    default:
      return "text-muted-foreground bg-muted";
  }
}

export function SyncStatusPanel() {
  const t = useText();
  const [claims, setClaims] = useState<OfflineClaim[]>([]);
  const [isRetrying, setIsRetrying] = useState(false);

  const refresh = useCallback(async () => {
    const all = await getAllOfflineClaims();
    setClaims(all);
  }, []);

  useEffect(() => {
    const initial = setTimeout(refresh, 0);
    // Poll every few seconds while this panel is mounted — simplest way to
    // reflect syncEngine's background progress without adding a pub/sub
    // layer for what's a low-frequency, low-stakes UI update.
    const interval = setInterval(refresh, 3000);
    return () => { clearTimeout(initial); clearInterval(interval); };
  }, [refresh]);

  if (claims.length === 0) {
    return null; // nothing queued locally — don't clutter the page
  }

  const handleRetryAll = async () => {
    setIsRetrying(true);
    try {
      await syncPendingClaims();
      await refresh();
    } finally {
      setIsRetrying(false);
    }
  };

  const handleDiscard = async (localId: string) => {
    const confirmed = window.confirm(
      t("Discard this unsent claim permanently?", "यह अधूरा दावा हमेशा के लिए हटाएँ?")
    );
    if (!confirmed) return;
    await deleteOfflineClaim(localId);
    await refresh();
  };

  return (
    <section className="rounded-lg border border-border p-4 mb-4">
      <div className="flex items-center justify-between mb-3">
        <h2 className="font-outfit text-base font-semibold">
          {t("On this device", "इस डिवाइस पर")} ({claims.length})
        </h2>
        <button
          type="button"
          onClick={handleRetryAll}
          disabled={isRetrying}
          className="text-sm px-3 py-1 rounded-md border border-border hover:bg-muted disabled:opacity-50"
        >
          {isRetrying ? t("Retrying…", "फिर कोशिश हो रही है…") : t("Retry now", "फिर कोशिश करें")}
        </button>
      </div>

      <ul className="space-y-2">
        {claims.map((claim) => (
          <li
            key={claim.localId}
            className="flex items-start justify-between gap-3 rounded-md border border-border/60 p-3"
          >
            <div className="min-w-0">
              <p className="text-sm font-medium truncate">
                {claim.incidentType} — {claim.cropType}
              </p>
              <p className="text-xs text-muted-foreground truncate">
                {claim.village}, {claim.district}
              </p>
              {claim.syncStatus === "failed" && claim.lastError && (
                <p className="text-xs text-red-600 mt-1">{t(claim.lastError, /401|403|auth|session|sign in/i.test(claim.lastError)
                    ? "मूल खाते से फिर लॉग इन करें।"
                    : /4\d\d/.test(claim.lastError) ? "दावा स्वीकार नहीं हुआ। फ़ोटो और जानकारी जाँचें।"
                    : "अपलोड नहीं हुआ। इंटरनेट जाँचकर फिर कोशिश करें।")}</p>
              )}
            </div>
            <div className="flex flex-col items-end gap-2 shrink-0">
              <span
                className={`text-xs px-2 py-0.5 rounded-full whitespace-nowrap ${statusColor(claim.syncStatus)}`}
              >
                {t(statusLabel(claim.syncStatus), {
                  pending: "अपलोड बाकी", syncing: "भेज रहे हैं", synced: "अपलोड पूरा", failed: "अपलोड विफल"
                }[claim.syncStatus])}
              </span>
              {claim.syncStatus === "failed" && (
                <button
                  type="button"
                  onClick={() => handleDiscard(claim.localId)}
                  className="text-xs text-muted-foreground underline hover:text-foreground"
                >
                  {t("Discard", "हटाएँ")}
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
