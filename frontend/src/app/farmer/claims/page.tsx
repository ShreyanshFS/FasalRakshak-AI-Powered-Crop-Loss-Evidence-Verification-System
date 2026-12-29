"use client";
import { useText } from "@/app/providers";

import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { logout, ownerId } from "@/lib/session";
import { apiError, apiService, LossReportOut } from "@/lib/api";
import { ArrowLeft, Clock, CheckCircle2, XCircle, AlertCircle, Cpu, Calendar, CloudRain, ChevronRight, Download, Loader2 } from "lucide-react";
import Link from "next/link";
import { SyncStatusPanel } from "@/components/SyncStatusPanel";

// Phase 7.2 — mirrors backend CERTIFICATE_ELIGIBLE_STATUSES in reports.py;
// a certificate can only be issued once a claim is actually approved.
const CERTIFICATE_ELIGIBLE_STATUSES = new Set(["verified"]);

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export default function FarmerClaimsPage() {
  const t = useText();
  const [owner, setOwner] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      const user = ownerId();
      if (!user) window.location.replace("/login?redirect=/farmer/claims");
      else setOwner(user);
    }, 0);
    return () => clearTimeout(timer);
  }, []);

  const { data: claims, isLoading, isError, error } = useQuery({
    queryKey: ["farmer-claims", owner],
    queryFn: () => apiService.getMyReports(),
    retry: false,
    enabled: !!owner,
  });

  return (
    <main className="min-h-screen bg-background flex flex-col w-full md:max-w-7xl mx-auto border-x border-border shadow-2xl relative">
      <header className="p-4 border-b border-border bg-card/80 backdrop-blur-md sticky top-0 z-10 flex justify-between items-center">
        <div className="flex items-center gap-3">
          <Link href="/farmer" className="text-zinc-400 hover:text-white transition-colors">
            <ArrowLeft size={20} />
          </Link>
          <h1 className="font-display font-semibold text-lg text-primary">{t("My Claims", "मेरे दावे")}</h1>
        </div>
        <button onClick={logout}>{t("Sign out", "लॉग आउट")}</button>
      </header>

      <div className="flex-1 p-6 flex flex-col gap-4 overflow-y-auto">
        <SyncStatusPanel />

        {isLoading ? (
          <div className="flex flex-col items-center justify-center flex-1 space-y-4">
            <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin" />
            <p className="text-zinc-400">{t("Loading claims...", "दावे लोड हो रहे हैं...")}</p>
          </div>
        ) : isError ? (
          <div className="flex flex-col items-center justify-center flex-1 text-center">
            <AlertCircle className="text-red-500 mb-4" size={48} />
            <p className="text-white font-medium">{t("Failed to load claims", "दावे लोड नहीं हुए")}</p>
            <p className="text-red-400 text-sm mt-2">{t(error?.message || "Check your connection", "इंटरनेट और अपना खाता जाँचें।")}</p>
          </div>
        ) : claims && claims.length > 0 ? (
          <>
            {(() => {
              const drafts = claims.filter((c) => c.status === "pending_farmer_confirmation");
              const rest = claims.filter((c) => c.status !== "pending_farmer_confirmation");
              return (
                <>
                  {drafts.length > 0 && (
                    <section className="mb-2">
                      <h2 className="text-sm font-semibold text-amber-400 flex items-center gap-1.5 mb-3">
                        <CloudRain size={14} />
                        {t("Pending Confirmation", "पुष्टि बाकी है")} ({drafts.length})
                      </h2>
                      <div className="flex flex-col gap-3">
                        {drafts.map((claim) => (
                          <DraftClaimCard key={claim.id} claim={claim} />
                        ))}
                      </div>
                    </section>
                  )}
                  {rest.map((claim) => (
                    <ClaimCard key={claim.id} claim={claim} />
                  ))}
                </>
              );
            })()}
          </>
        ) : (
          <div className="flex flex-col items-center justify-center flex-1 text-center">
            <AlertCircle className="text-zinc-600 mb-4" size={48} />
            <p className="text-white font-medium">{t("No Claims Found", "कोई दावा नहीं मिला")}</p>
            <p className="text-zinc-400 text-sm mt-2">{t("You have not submitted any crop loss reports yet.", "आपने अभी तक फ़सल के नुकसान का कोई दावा नहीं भेजा है।")}</p>
          </div>
        )}
      </div>
    </main>
  );
}

function DraftClaimCard({ claim }: { claim: LossReportOut }) {
  const t = useText();
  // Points to the real submission wizard at /farmer (frontend/src/app/farmer/page.tsx),
  // not /farmer/submit — that route never existed. draft_id is read there via
  // useSearchParams and threaded through both the online and offline submit paths.
  return (
    <Link
      href={`/farmer?draft_id=${claim.id}`}
      className="bg-amber-500/5 border border-amber-500/30 rounded-xl p-4 flex justify-between items-center hover:bg-amber-500/10 transition-colors"
    >
      <div>
        <h3 className="font-semibold text-white">{claim.crop_type} {t("Possible crop loss", "संभावित फ़सल नुकसान")}</h3>
        <p className="text-xs text-zinc-400 flex items-center gap-1 mt-1">
          <Calendar size={12} /> {new Date(claim.incident_time).toLocaleDateString()}
        </p>
        <p className="text-xs text-amber-400 mt-1.5">
          {t("Weather event matched near your farm — add a photo to confirm this claim", "खेत के पास मौसम की घटना दर्ज हुई। पुष्टि के लिए फ़ोटो जोड़ें।")}
        </p>
      </div>
      <ChevronRight className="text-amber-400 shrink-0" size={20} />
    </Link>
  );
}

function ClaimCard({ claim }: { claim: LossReportOut }) {
  const [expanded, setExpanded] = useState(false);

  // Phase 7.2 — Download Certificate
  const certificateMutation = useMutation({
    mutationFn: () => apiService.getReportCertificate(claim.id),
    onSuccess: ({ blob, filename }) => downloadBlob(blob, filename),
  });

  const t = useText();
  const getStatusDetails = (status: string) => {
    switch (status) {
      case "verified":
        return { icon: CheckCircle2, color: "text-emerald-500", text: t("Approved", "स्वीकृत"), bg: "bg-emerald-500/10" };
      case "rejected":
        return { icon: XCircle, color: "text-red-500", text: t("Rejected", "अस्वीकृत"), bg: "bg-red-500/10" };
      case "more_info_required":
        return { icon: AlertCircle, color: "text-amber-500", text: t("Action Needed", "कार्रवाई आवश्यक"), bg: "bg-amber-500/10" };
      default:
        return { icon: Clock, color: "text-blue-400", text: t("Under Review", "जाँच जारी है"), bg: "bg-blue-400/10" };
    }
  };

  const StatusIcon = getStatusDetails(claim.status).icon;
  const statusColor = getStatusDetails(claim.status).color;
  const statusBg = getStatusDetails(claim.status).bg;

  return (
    <div className="bg-zinc-900 border border-border rounded-xl overflow-hidden transition-all duration-300">
      <div
        className="p-4 cursor-pointer hover:bg-zinc-800/50 flex justify-between items-start"
        role="button" tabIndex={0} aria-expanded={expanded}
        onKeyDown={event => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            setExpanded(!expanded);
          }
        }}
        onClick={() => setExpanded(!expanded)}
      >
        <div>
          <h3 className="font-semibold text-white">{claim.crop_type} Loss</h3>
          <p className="text-xs text-zinc-400 flex items-center gap-1 mt-1">
            <Calendar size={12} /> {new Date(claim.incident_time).toLocaleDateString()}
          </p>
        </div>
        <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${statusBg} ${statusColor}`}>
          <StatusIcon size={14} />
          {getStatusDetails(claim.status).text}
        </div>
      </div>

      {expanded && (
        <div className="p-4 border-t border-border/50 bg-zinc-950/50">
          <div className="relative pl-6 space-y-6 before:absolute before:inset-y-0 before:left-[11px] before:w-[2px] before:bg-zinc-800">

            {/* Step 1: Submission */}
            <div className="relative">
              <div className="absolute -left-6 top-1 w-6 h-6 rounded-full bg-primary/20 border-2 border-primary flex items-center justify-center">
                <div className="w-2 h-2 rounded-full bg-primary" />
              </div>
              <div>
                <p className="text-sm font-medium text-white">{t("Claim Submitted", "दावा भेजा गया")}</p>
                <p className="text-xs text-zinc-400 mt-0.5">{new Date(claim.incident_time).toLocaleString()}</p>
                <p className="text-xs text-zinc-500 mt-1">{t("Reason:", "कारण")} {claim.incident_type}</p>
              </div>
            </div>

            {/* Step 2: AI Verification */}
            <div className="relative">
              <div className={`absolute -left-6 top-1 w-6 h-6 rounded-full border-2 flex items-center justify-center bg-card ${claim.ai_assessment ? 'border-primary' : 'border-zinc-700'}`}>
                <Cpu size={12} className={claim.ai_assessment ? 'text-primary' : 'text-zinc-600'} />
              </div>
              <div>
                <p className={`text-sm font-medium ${claim.ai_assessment ? 'text-white' : 'text-zinc-500'}`}>{t("Evidence checks", "प्रमाण की जाँच")}</p>
                {claim.ai_assessment ? (
                  <div className="mt-2 space-y-1">
                    <p className="text-xs text-emerald-400">{t("Analysis Complete", "जाँच पूरी हुई")}</p>
                    <p className="text-xs text-zinc-400">{t("Confidence Score:", "प्रमाण का स्कोर")} <span className="text-white">{claim.confidence_score}%</span></p>
                    <p className="text-xs text-zinc-400">{t("Photo quality", "फ़ोटो की गुणवत्ता")} <span className="text-white">{claim.ai_assessment.quality_score}%</span></p>
                  </div>
                ) : (
                  <p className="text-xs text-zinc-600 mt-0.5">{t("Pending system analysis...", "जाँच बाकी है...")}</p>
                )}
              </div>
            </div>

            {/* Step 3: Official Decision */}
            <div className="relative">
              <div className={`absolute -left-6 top-1 w-6 h-6 rounded-full border-2 flex items-center justify-center bg-card ${['verified','rejected','more_info_required'].includes(claim.status) ? 'border-primary' : 'border-zinc-700'}`}>
                {['verified','rejected','more_info_required'].includes(claim.status) ? (
                  <StatusIcon size={12} className={statusColor} />
                ) : (
                  <Clock size={12} className="text-zinc-600" />
                )}
              </div>
              <div>
                <p className={`text-sm font-medium ${['verified','rejected','more_info_required'].includes(claim.status) ? 'text-white' : 'text-zinc-500'}`}>{t("Official Verification", "अधिकारी की जाँच")}</p>
                {['verified','rejected','more_info_required'].includes(claim.status) ? (
                  <>
                    <p className={`text-xs mt-1 ${statusColor}`}>{getStatusDetails(claim.status).text}</p>
                    {claim.review_remarks && <p className="mt-2 text-sm text-zinc-300">{claim.review_remarks}</p>}
                    {CERTIFICATE_ELIGIBLE_STATUSES.has(claim.status) && (
                      <div className="mt-3">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            certificateMutation.mutate();
                          }}
                          disabled={certificateMutation.isPending}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-primary/10 text-primary hover:bg-primary/20 border border-primary/20 transition-colors disabled:opacity-50"
                        >
                          {certificateMutation.isPending ? (
                            <Loader2 size={12} className="animate-spin" />
                          ) : (
                            <Download size={12} />
                          )}
                          {t("Download Certificate", "प्रमाणपत्र डाउनलोड करें")}
                        </button>
                        {certificateMutation.isError && (
                          <p className="text-xs text-red-400 mt-1.5">
                            {apiError(certificateMutation.error, t("Could not generate certificate.", "प्रमाणपत्र नहीं बना।"))}
                          </p>
                        )}
                      </div>
                    )}
                  </>
                ) : (
                  <p className="text-xs text-zinc-600 mt-0.5">{t("Awaiting official review", "अधिकारी की जाँच बाकी है")}</p>
                )}
              </div>
            </div>

          </div>
        </div>
      )}
    </div>
  );
}
