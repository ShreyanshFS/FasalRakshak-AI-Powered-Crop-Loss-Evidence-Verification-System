import { farmerId } from "../session";
/**
 * Offline Local Data Layer — Phase 8.2
 *
 * IndexedDB store for claims captured while offline. A farmer can fill the
 * submission form and take a photo with zero connectivity; everything lands
 * here first, then the sync engine (8.4) pushes it to
 * POST /api/reports/submit once the device is back online.
 *
 * Mirrors the multipart fields that endpoint already accepts (see
 * backend/app/api/reports.py::submit_loss_report), plus a client-only
 * `localId` and `syncStatus` for offline bookkeeping. `draftId` is optional
 * and only set when this capture is confirming an existing weather-triggered
 * draft (Phase 6.4) — passed through unchanged to the backend.
 *
 * Requires the `idb` package: `npm install idb`
 */
import { openDB, type DBSchema, type IDBPDatabase } from "idb";

export type SyncStatus = "pending" | "syncing" | "synced" | "failed";

export interface OfflineClaim {
  owner: string;
  localId: string; // client-generated UUID, primary key
  draftId: string | null; // server-side pending_farmer_confirmation id, if confirming a draft
  cropType: string;
  incidentType: string;
  village: string;
  district: string;
  state: string;
  lat: number;
  lng: number;
  incidentTime: string; // ISO-8601
  description: string;
  photo: Blob;
  photoName: string;
  photoType: string;
  createdAt: string; // ISO-8601, when captured locally
  syncStatus: SyncStatus;
  syncAttempts: number;
  lastError: string | null;
  serverReportId: string | null; // populated once synced
  rejected?: boolean; // the server refused it; only a manual retry sends it again
}

interface FasalRakshakDB extends DBSchema {
  draft_claims: {
    key: string;
    value: OfflineClaim;
    indexes: { "by-status": SyncStatus; "by-createdAt": string };
  };
}

const DB_NAME = "fasalrakshak-offline";
const DB_VERSION = 1;
const STORE_NAME = "draft_claims";

let dbPromise: Promise<IDBPDatabase<FasalRakshakDB>> | null = null;

function getDB(): Promise<IDBPDatabase<FasalRakshakDB>> {
  if (!dbPromise) {
    dbPromise = openDB<FasalRakshakDB>(DB_NAME, DB_VERSION, {
      upgrade(db) {
        const store = db.createObjectStore(STORE_NAME, { keyPath: "localId" });
        store.createIndex("by-status", "syncStatus");
        store.createIndex("by-createdAt", "createdAt");
      },
    });
  }
  return dbPromise;
}

/** A UUID, which the server also uses as the claim's id so a resend is never a second claim. */
export function generateLocalId(): string {
  if (typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  // crypto.randomUUID is missing in older WebViews and on plain-HTTP pages.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}

export async function saveOfflineClaim(
  claim: Omit<OfflineClaim, "syncStatus" | "syncAttempts" | "lastError" | "serverReportId">
): Promise<void> {
  const db = await getDB();
  if (!claim.owner || claim.owner !== farmerId()) throw new Error("Farmer session changed");
  await db.add(STORE_NAME, {
    ...claim,
    syncStatus: "pending",
    syncAttempts: 0,
    lastError: null,
    serverReportId: null,
  });
}

function isOwned(claim: OfflineClaim) {
  return Boolean(claim.owner) && claim.owner === farmerId();
}

export async function getAllOfflineClaims(): Promise<OfflineClaim[]> {
  const db = await getDB();
  const all = await db.getAll(STORE_NAME);
  return all.filter(isOwned).sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}

export async function getPendingOfflineClaims(): Promise<OfflineClaim[]> {
  const db = await getDB();
  const pending = await db.getAllFromIndex(STORE_NAME, "by-status", "pending");
  const failed = await db.getAllFromIndex(STORE_NAME, "by-status", "failed");
  // "syncing" means a tab was closed mid-upload. Only one sync runs at a time.
  const interrupted = await db.getAllFromIndex(STORE_NAME, "by-status", "syncing");
  return [...pending, ...failed, ...interrupted].filter(isOwned).sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}

export async function updateClaimStatus(
  localId: string,
  patch: Partial<Pick<OfflineClaim, "syncStatus" | "syncAttempts" | "lastError" | "serverReportId" | "rejected">>
): Promise<void> {
  const db = await getDB();
  const existing = await db.get(STORE_NAME, localId);
  if (!existing || !isOwned(existing)) return;
  await db.put(STORE_NAME, { ...existing, ...patch });
}

export async function deleteOfflineClaim(localId: string): Promise<void> {
  const db = await getDB();
  const claim = await db.get(STORE_NAME, localId);
  if (claim && isOwned(claim)) await db.delete(STORE_NAME, localId);
}

export async function countPendingOfflineClaims(): Promise<number> {
  const pending = await getPendingOfflineClaims();
  return pending.length;
}
