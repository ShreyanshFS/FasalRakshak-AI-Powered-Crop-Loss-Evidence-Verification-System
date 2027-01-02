"use client";

import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { apiService } from "@/lib/api";

export function CertificateButton({ reportId }: { reportId: string }) {
  const download = useMutation({ mutationFn: () => apiService.downloadCertificate(reportId) });
  return (
    <div>
      <button
        type="button"
        disabled={download.isPending}
        onClick={() => download.mutate()}
        className="mt-2 inline-flex items-center gap-2 rounded-lg border border-border bg-zinc-800 px-3 py-2 text-xs font-medium text-white hover:bg-zinc-700 disabled:opacity-50"
      >
        <Download size={14} /> {download.isPending ? "Preparing…" : "Download certificate"}
      </button>
      {download.isError && (
        <p role="alert" className="mt-1 text-xs text-red-400">Could not download it. Try again.</p>
      )}
    </div>
  );
}
