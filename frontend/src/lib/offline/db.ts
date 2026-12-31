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

/** Generates a client-side id without requiring a crypto.randomUUID polyfill check at call sites. */
export function generateLocalId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  // Fallback for older WebViews sometimes seen on low-end Android devices in
  // low-connectivity rural areas — this is exactly the audience Phase 8 targets.
  return `local-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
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
  return [...pending, ...failed].filter(isOwned).sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}

export async function updateClaimStatus(
  localId: string,
  patch: Partial<Pick<OfflineClaim, "syncStatus" | "syncAttempts" | "lastError" | "serverReportId">>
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
