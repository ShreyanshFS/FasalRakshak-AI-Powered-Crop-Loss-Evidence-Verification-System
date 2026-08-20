import { openDB, DBSchema } from "idb";

export interface OfflineReport {
  id: string;
  // Phase 6.4 — when set, this offline submission is confirming an existing
  // weather-triggered draft (status=pending_farmer_confirmation) rather than
  // creating a new report. Passed straight through to the backend on sync.
  draft_id?: string | null;
  crop_type: string;
  incident_type: string;
  village: string;
  district: string;
  state: string;
  lat: number;
  lng: number;
  incident_time: string;
  description: string;
  file_buffer: ArrayBuffer;
  file_type: string;
  timestamp: number;
}

interface FasalRakshakDB extends DBSchema {
  "offline-reports": {
    key: string;
    value: OfflineReport;
  };
}

const DB_NAME = "FasalRakshakDB";
const STORE_NAME = "offline-reports";

export async function initDB() {
  return openDB<FasalRakshakDB>(DB_NAME, 1, {
    upgrade(db) {
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    },
  });
}

export async function saveOfflineReport(report: OfflineReport) {
  const db = await initDB();
  await db.put(STORE_NAME, report);
}

export async function getOfflineReports() {
  const db = await initDB();
  return db.getAll(STORE_NAME);
}

export async function removeOfflineReport(id: string) {
  const db = await initDB();
  await db.delete(STORE_NAME, id);
}
