/**
 * OfflineProvider — Phase 8.1 wiring
 *
 * A minimal client component whose only job is to call
 * registerOfflineSupport() once when the app mounts. Renders nothing itself
 * — drop it into your root layout alongside your existing children.
 *
 * Must be a Client Component ("use client") since service workers and
 * IndexedDB are browser-only APIs unavailable during server rendering.
 */
"use client";

import { useEffect } from "react";
import { registerOfflineSupport } from "@/lib/offline/registerSW";

export function OfflineProvider() {
  useEffect(() => {
    void registerOfflineSupport();
    const changed = (event: StorageEvent) => {
      if (event.key === "access_token" || !event.key) window.location.reload();
    };
    window.addEventListener("storage", changed);
    return () => window.removeEventListener("storage", changed);
  }, []);

  return null;
}
