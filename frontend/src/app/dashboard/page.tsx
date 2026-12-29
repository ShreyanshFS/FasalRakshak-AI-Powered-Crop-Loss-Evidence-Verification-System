"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { Search, Map as MapIcon, List, CheckCircle2, XCircle, AlertTriangle, CloudRain, Fingerprint, Activity, Clock, Loader2, MapPin, Layers, Download, FileDown, X } from "lucide-react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useText } from "@/app/providers";
import { logout } from "@/lib/session";
import { apiError, apiService, WeatherSummary, GeoCluster } from "@/lib/api";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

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

export default function OfficialDashboard() {
  const t = useText();
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<"map" | "list">("list");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const [remarks, setRemarks] = useState("");
  const [authReady, setAuthReady] = useState(false);

  const [userRole, setUserRole] = useState<string | null>(null);
  const [showBatchExport, setShowBatchExport] = useState(false);
  const queryClient = useQueryClient();

  // Phase 5 — real auth gate. Replaces the old hardcoded official demo
  // auto-login/auto-register loop. Requires an "official" or "admin" role
  // token; anything else (missing, expired, or a "farmer" token) sends the
  // user to /login with a redirect back to /dashboard.
  useEffect(() => {
    const checkAuth = () => {
      const token = localStorage.getItem("access_token");
      if (!token) {
        router.replace("/login?redirect=%2Fdashboard");
        return;
      }
      try {
        const payload = JSON.parse(atob(token.split(".")[1]));
        if (payload.role !== "official" && payload.role !== "admin") {
          router.replace("/login?redirect=%2Fdashboard");
          return;
        }
        setUserRole(payload.role);
        setAuthReady(true);
      } catch {
        router.replace("/login?redirect=%2Fdashboard");
      }
    };
    // Defer to next tick — avoids "Router action dispatched before initialization" in Next.js 16
    const timer = setTimeout(checkAuth, 0);
    return () => clearTimeout(timer);
  }, [router]);

  // Fetch Reports — only after official token is confirmed
  const { data: reports, isLoading, isError, error } = useQuery({
    queryKey: ["reports"],
    queryFn: () => apiService.getReports(),
    retry: false,
    enabled: authReady,
  });

  // Fetch GIS cluster summary — independent query, powers the map tab
  const { data: geoClusters } = useQuery({
    queryKey: ["geo-summary"],
    queryFn: () => apiService.getGeoSummary(),
    retry: false,
    enabled: authReady,
    refetchInterval: 30_000,  // refresh every 30s so new reports appear
  });

  // Update Status Mutation
  const mutation = useMutation({
    mutationFn: ({ id, status, rmk }: { id: string, status: string, rmk: string }) =>
      apiService.updateReportStatus(id, status, rmk),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["reports"] });
      setRemarks("");
    }
  });

  // Phase 7.2 — Download Certificate mutation
  const certificateMutation = useMutation({
    mutationFn: (reportId: string) => apiService.getReportCertificate(reportId),
    onSuccess: ({ blob, filename }) => downloadBlob(blob, filename),
  });

  const [query, setQuery] = useState("");
  const visible = reports?.filter(r => [r.farmer_name, r.id, r.village, r.district, r.crop_type]
    .some(value => value.toLowerCase().includes(query.trim().toLowerCase())));
  const selectedReport = reports?.find(r => r.id === selectedReportId) || null;

  const handleStatusUpdate = (status: string) => {
    if (!selectedReportId) return;
    mutation.mutate({ id: selectedReportId, status, rmk: remarks });
  };

  const getStatusColor = (status: string) => {
    if (status === "verified") return "text-emerald-500 bg-emerald-500/10 border-emerald-500/20";
    if (status === "rejected") return "text-red-500 bg-red-500/10 border-red-500/20";
    return "text-blue-400 bg-blue-500/10 border-blue-500/20";
  };

  return (
    <div className="flex h-[calc(100dvh-2rem)] bg-background text-foreground overflow-hidden">
      {/* LEFT SIDEBAR: Inbox */}
      <aside className={`w-full md:w-80 lg:w-96 shrink-0 border-r border-border bg-card flex-col z-10 shadow-2xl relative ${selectedReport || activeTab === "map" ? "hidden md:flex" : "flex"}`}>
        <div className="p-6 border-b border-border">
          <button className="float-right text-sm text-zinc-300" onClick={logout}>{t("Sign out", "लॉग आउट")}</button>
          <Link href="/" className="font-display font-bold text-xl text-white mb-6 block">
            Fasal<span className="text-primary">Rakshak</span> HQ
          </Link>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" size={18} />
            <input
              type="text"
              value={query} onChange={e => setQuery(e.target.value)}
              placeholder={t("Search reports or farmers...", "दावा या किसान खोजें")}
              className="w-full bg-input border border-border rounded-lg pl-10 pr-4 py-2.5 text-sm text-white focus:ring-2 focus:ring-primary outline-none"
            />
          </div>
          <div className="flex gap-2 mt-4 p-1 bg-zinc-900 rounded-lg">
            <button
              onClick={() => { setSelectedReportId(null); setActiveTab("list"); }}
              className={`flex-1 flex items-center justify-center gap-2 py-1.5 text-sm font-medium rounded-md transition-colors ${activeTab === "list" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-white"}`}
            >
              <List size={16} /> {t("Inbox", "दावे")}
            </button>
            <button
              onClick={() => { setSelectedReportId(null); setActiveTab("map"); }}
              className={`flex-1 flex items-center justify-center gap-2 py-1.5 text-sm font-medium rounded-md transition-colors ${activeTab === "map" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-white"}`}
            >
              <MapIcon size={16} /> {t("GIS Map", "नक्शा")}
            </button>
          </div>
          {userRole === "admin" && (
            <button
              onClick={() => setShowBatchExport(true)}
              className="w-full mt-3 flex items-center justify-center gap-2 py-2 text-sm font-medium rounded-lg bg-primary/10 text-primary hover:bg-primary/20 border border-primary/20 transition-colors"
            >
              <FileDown size={16} /> {t("Compile PMFBY Batch", "पीएमएफबीवाई सूची बनाएँ")}
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {isLoading || !authReady ? (
            <div className="flex justify-center p-8 text-zinc-500"><Loader2 className="animate-spin" /></div>
          ) : isError ? (
            <div className="p-4 text-center">
              <AlertTriangle className="text-red-500 mx-auto mb-2" size={24} />
              <p className="text-red-400 text-sm">{t(error?.message || "Failed to load reports.", "रिपोर्ट लोड नहीं हुई।")}</p>
            </div>
          ) : visible?.map((report) => (
            <div
              key={report.id}
              role="button" tabIndex={0}
              onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.click(); } }}
              onClick={() => { setActiveTab("list"); setSelectedReportId(report.id); setRemarks(""); mutation.reset(); }}
              className={`p-4 rounded-xl cursor-pointer transition-all border ${selectedReportId === report.id ? "bg-primary/10 border-primary/50" : "bg-zinc-900/50 border-transparent hover:bg-zinc-900"}`}
            >
              <div className="flex justify-between items-start mb-2">
                <h3 className="font-semibold text-white">{report.farmer_name}</h3>
                <span className="text-xs text-zinc-500 flex items-center gap-1">
                  <Clock size={12}/> {new Date(report.incident_time).toLocaleDateString()}
                </span>
              </div>
              <div className="flex items-center gap-2 text-sm mb-3">
                <span className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">{report.crop_type}</span>
                <span className={`px-2 py-0.5 rounded border text-xs capitalize ${getStatusColor(report.status)}`}>
                  {report.status.replace("_", " ")}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Activity size={14} className={report.confidence_score >= 80 ? "text-emerald-500" : "text-warning"} />
                  <span className={`text-sm font-bold ${report.confidence_score >= 80 ? "text-emerald-500" : "text-warning"}`}>
                    {report.confidence_score}% {t("Evidence", "प्रमाण")}
                  </span>
                </div>
              </div>
            </div>
          ))}
          {visible?.length === 0 && <p className="text-center text-zinc-500 py-8">{t("No reports found.", "कोई रिपोर्ट नहीं मिली।")}</p>}
        </div>
      </aside>

      {/* MAIN CONTENT AREA */}
      <main className={`flex-1 min-w-0 relative flex-col bg-zinc-950 ${selectedReport || activeTab === "map" ? "flex" : "hidden md:flex"}`}>
        <button className="md:hidden z-20 self-start p-3 bg-emerald-950 text-emerald-100" onClick={() => { setActiveTab("list"); setSelectedReportId(null); }}>
          {t("Back to inbox", "दावों पर लौटें")}
        </button>

        {activeTab === "map" && (
          <ClusteredMapComponent clusters={geoClusters || []} />
        )}

        {/* EVIDENCE INTELLIGENCE DRAWER */}
        {selectedReport && (
          <div className="w-full max-w-4xl mx-auto p-4 lg:p-8 z-10 flex flex-col gap-6 overflow-y-auto backdrop-blur-sm bg-background/80 my-2 rounded-2xl border border-border shadow-2xl">
            <header className="flex flex-wrap gap-4 items-start justify-between">
              <div>
                <h2 className="text-3xl font-display font-bold text-white mb-2">{t("Claim ID:", "दावा संख्या")} <span className="text-zinc-500 font-mono text-xl">{selectedReport.id.split('-')[0]}</span></h2>
                <p className="text-zinc-400 flex items-center gap-2 text-sm">
                  <MapPin size={14} /> {selectedReport.village}, {selectedReport.district}
                  <span className="text-zinc-600 font-mono">({selectedReport.location.lat.toFixed(4)}, {selectedReport.location.lng.toFixed(4)})</span>
                </p>
                <p className="text-zinc-400 text-sm mt-1">{t("Incident:", "घटना")} {selectedReport.incident_type}</p>
              </div>
              <div className="flex flex-col max-w-full gap-2">
                <div className="flex flex-wrap gap-2">
                  {CERTIFICATE_ELIGIBLE_STATUSES.has(selectedReport.status) && (
                    <button
                      onClick={() => certificateMutation.mutate(selectedReport.id)}
                      disabled={certificateMutation.isPending}
                      className="flex items-center gap-2 px-5 py-2 rounded-xl font-semibold bg-primary/10 text-primary hover:bg-primary/20 transition-colors border border-primary/20 disabled:opacity-50"
                    >
                      {certificateMutation.isPending ? (
                        <Loader2 size={16} className="animate-spin" />
                      ) : (
                        <Download size={16} />
                      )}
                      {t("Certificate", "प्रमाणपत्र")}
                    </button>
                  )}
                  <button
                    onClick={() => handleStatusUpdate("verified")}
                    disabled={mutation.isPending}
                    className="flex items-center gap-2 px-5 py-2 rounded-xl font-semibold bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20 transition-colors border border-emerald-500/20 disabled:opacity-50"
                  >
                    <CheckCircle2 size={16} /> {t("Approve", "स्वीकृत करें")}
                  </button>
                  <button
                    onClick={() => handleStatusUpdate("rejected")}
                    disabled={mutation.isPending}
                    className="flex items-center gap-2 px-5 py-2 rounded-xl font-semibold bg-red-500/10 text-red-500 hover:bg-red-500/20 transition-colors border border-red-500/20 disabled:opacity-50"
                  >
                    <XCircle size={16} /> {t("Reject", "अस्वीकार करें")}
                  </button>
                </div>
                {mutation.isError && <p role="alert" className="text-red-400">
                  {apiError(mutation.error, t("Decision could not be saved.", "निर्णय सहेजा नहीं गया।"))}
                </p>}
                {certificateMutation.isError && (
                  <p className="text-xs text-red-400">
                    {apiError(certificateMutation.error, t("Could not generate certificate.", "प्रमाणपत्र नहीं बना।"))}
                  </p>
                )}
                <input
                  type="text"
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder={t("Reason required for rejection", "अस्वीकृति का कारण लिखें")}
                  className="bg-input border border-border text-xs text-white rounded px-3 py-1.5 w-full outline-none focus:border-primary"
                />
              </div>
            </header>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Evidence Photo */}
              <div className="lg:col-span-2 bg-card rounded-2xl p-2 aspect-[4/3] relative overflow-hidden flex items-center justify-center border border-border">
                {selectedReport.evidence_image_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={selectedReport.evidence_image_url} alt="Crop Evidence" className="w-full h-full object-cover rounded-xl" />
                ) : (
                  <p className="text-zinc-500 text-sm">{t("Image unavailable (Pending MinIO sync)", "फ़ोटो अभी उपलब्ध नहीं है")}</p>
                )}
              </div>

              {/* AI Score Breakdown */}
              <div className="col-span-1 flex flex-col gap-4">
                <div className="bg-card p-6 rounded-2xl border-t-4 border-t-primary shadow-xl">
                  <h3 className="text-zinc-400 text-sm font-medium mb-1">{t("Composite Evidence score", "प्रमाण का संयुक्त स्कोर")}</h3>
                  <div className="text-5xl font-display font-bold text-white mb-4">
                    {selectedReport.confidence_score}<span className="text-xl text-zinc-500">%</span>
                  </div>

                  {selectedReport.ai_assessment ? (
                    <div className="space-y-4">
                      <p className="text-xs text-zinc-300">{t("Damage assessment requires official review.", "नुकसान का आकलन अधिकारी करेंगे।")}</p>
                      <div className="flex justify-between text-xs">
                        <span>{t("RGB VARI (proxy)", "आरजीबी VARI (अनुमान)")}</span>
                        <span>{selectedReport.ai_assessment.rgb_vari?.toFixed(4) ?? t("Unavailable", "उपलब्ध नहीं")}</span>
                      </div>
                      <div className="flex justify-between text-xs">
                        <span className="flex gap-1"><CloudRain size={12}/> {t("Weather match", "मौसम का मिलान")}</span>
                        <span>{selectedReport.ai_assessment.weather_correlation == null
                          ? t("Unavailable", "उपलब्ध नहीं") : selectedReport.ai_assessment.weather_correlation + "%"}</span>
                      </div>
                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="text-zinc-400 flex items-center gap-1"><Fingerprint size={12}/> {t("Quality (Blur)", "फ़ोटो की स्पष्टता")}</span>
                          <span className="text-emerald-400">{selectedReport.ai_assessment.quality_score}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-800 rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-400 transition-all duration-1000" style={{ width: `${selectedReport.ai_assessment.quality_score}%` }} />
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-zinc-500 animate-pulse flex items-center gap-2"><Loader2 size={12} className="animate-spin" /> {t("Evidence checks pending...", "प्रमाण की जाँच बाकी है...")}</p>
                  )}
                </div>

                <div className="bg-card p-6 rounded-2xl flex-1 shadow-xl overflow-y-auto">
                  <h3 className="text-zinc-400 text-sm font-medium mb-4">{t("Integrity Flags", "जाँच के संकेत")}</h3>

                  {selectedReport.ai_assessment?.anomaly_flags.length === 0 ? (
                    <div className="flex items-start gap-3 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
                      <CheckCircle2 size={18} className="shrink-0 mt-0.5" />
                      <p className="text-xs leading-relaxed">{t("No warnings from completed checks.", "कोई चेतावनी नहीं मिली।")}</p>
                    </div>
                  ) : (
                    selectedReport.ai_assessment?.anomaly_flags.map((flag, i) => (
                      <div key={i} className={`flex items-start gap-3 p-3 rounded-lg border mb-3 ${
                        flag.severity === 'critical' ? 'bg-red-500/10 border-red-500/20 text-red-500' :
                        'bg-warning/10 border-warning/20 text-warning'
                      }`}>
                        <AlertTriangle size={18} className="shrink-0 mt-0.5" />
                        <div>
                          <p className="text-xs font-bold uppercase tracking-wider mb-1">{flag.flag_type}</p>
                          <p className="text-xs leading-relaxed opacity-90">{t(flag.reason, ({
                            unverified_location: "फ़ोटो का स्थान सत्यापित नहीं हो सका।",
                            location_mismatch: "फ़ोटो और खेत की दूरी " + flag.score + " किमी है।",
                            image_duplicate: "यह फ़ोटो पिछली फ़ोटो से मिलती है।",
                            blur_warning: "फ़ोटो धुंधली है।"
                          } as Record<string, string>)[flag.flag_type] ?? flag.reason)}</p>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {!selectedReport && activeTab === "list" && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center text-zinc-500 bg-background/50 backdrop-blur-sm">
            <List size={48} className="mb-4 opacity-20" />
            <p>{t("Select a report from the inbox to begin verification", "जाँच के लिए एक रिपोर्ट चुनें")}</p>
          </div>
        )}
      </main>

      {showBatchExport && <BatchExportModal onClose={() => setShowBatchExport(false)} />}
    </div>
  );
}

// ── Phase 7.3 — Admin modal to compile a PMFBY handoff batch ──────────────────
function BatchExportModal({ onClose }: { onClose: () => void }) {
  const t = useText();
  const [state, setState] = useState("");
  const [district, setDistrict] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      apiService.compilePmfbyBatch({
        state,
        district,
        date_range: { start, end },
      }),
  });

  // Backend requires district (min_length=1) — not optional, unlike a typical filter.
  const canSubmit =
    state.trim().length > 0 && district.trim().length > 0 && start.length > 0 && end.length > 0 && !mutation.isPending;
  const result = mutation.data;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="w-full max-w-lg bg-card border border-border rounded-2xl shadow-2xl p-6 relative max-h-[85vh] overflow-y-auto">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-zinc-500 hover:text-white transition-colors"
        >
          <X size={18} />
        </button>

        <h2 className="text-lg font-display font-bold text-white mb-1 flex items-center gap-2">
          <FileDown size={18} className="text-primary" /> {t("Compile PMFBY Batch", "पीएमएफबीवाई सूची बनाएँ")}
        </h2>
        <p className="text-xs text-zinc-500 mb-5">
          {t("Data export only — no payment or disbursement action is performed.", "केवल डेटा निर्यात होगा। कोई भुगतान नहीं होगा।")}
        </p>

        {!mutation.isSuccess ? (
          <div className="flex flex-col gap-3">
            <div>
              <label className="text-xs text-zinc-400 mb-1 block">{t("State *", "राज्य *")}</label>
              <input
                type="text"
                value={state}
                onChange={(e) => setState(e.target.value)}
                placeholder={t("e.g. Uttar Pradesh", "जैसे उत्तर प्रदेश")}
                className="w-full bg-input border border-border rounded-lg px-3 py-2 text-sm text-white outline-none focus:border-primary"
              />
            </div>
            <div>
              <label className="text-xs text-zinc-400 mb-1 block">{t("District *", "ज़िला *")}</label>
              <input
                type="text"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                placeholder={t("e.g. Kanpur Nagar", "जैसे कानपुर नगर")}
                className="w-full bg-input border border-border rounded-lg px-3 py-2 text-sm text-white outline-none focus:border-primary"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-zinc-400 mb-1 block">{t("From *", "आरंभ दिनांक *")}</label>
                <input
                  type="date"
                  value={start}
                  onChange={(e) => setStart(e.target.value)}
                  className="w-full bg-input border border-border rounded-lg px-3 py-2 text-sm text-white outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="text-xs text-zinc-400 mb-1 block">{t("To *", "अंतिम दिनांक *")}</label>
                <input
                  type="date"
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                  className="w-full bg-input border border-border rounded-lg px-3 py-2 text-sm text-white outline-none focus:border-primary"
                />
              </div>
            </div>

            {mutation.isError && (
              <p className="text-xs text-red-400">
                {apiError(mutation.error, t("Failed to compile batch.", "सूची नहीं बनी।"))}
              </p>
            )}

            <button
              onClick={() => mutation.mutate()}
              disabled={!canSubmit}
              className="mt-2 flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold bg-primary text-primary-foreground hover:opacity-90 transition-opacity disabled:opacity-40"
            >
              {mutation.isPending ? <Loader2 size={16} className="animate-spin" /> : <FileDown size={16} />}
              Compile Batch
            </button>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            <div className="flex items-start gap-3 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
              <CheckCircle2 size={18} className="shrink-0 mt-0.5" />
              <p className="text-xs leading-relaxed">{t("Batch compiled successfully. No payment action was performed.", "सूची बन गई। कोई भुगतान नहीं हुआ।")}</p>
            </div>

            <div className="bg-zinc-950 border border-border rounded-lg p-3 text-xs space-y-1">
              <p className="text-zinc-400">{t("Batch ID:", "सूची संख्या")} <span className="text-white font-mono">{result?.batch_id}</span></p>
              <p className="text-zinc-400">{t("Location:", "स्थान")} <span className="text-white">{result?.district}, {result?.state}</span></p>
              <p className="text-zinc-400">{t("Date range:", "अवधि")} <span className="text-white">{result?.date_range.start} → {result?.date_range.end}</span></p>
              <p className="text-zinc-400">{t("Claims included:", "कुल दावे")} <span className="text-white">{result?.claim_count}</span></p>
              {result && result.claim_count > 0 && (
                <button className="text-primary" onClick={() => downloadBlob(
                  new Blob([JSON.stringify(result, null, 2)], { type: "application/json" }),
                  "verified-claims-" + result.batch_id + ".json")}>
                  {t("Download verified claims (JSON)", "सत्यापित दावे डाउनलोड करें (JSON)")}
                </button>
              )}
              {result?.dataset_url && (
                <a
                  href={result.dataset_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 mt-1 text-primary hover:underline"
                >
                  <Download size={12} /> {t("Download dataset", "डेटा डाउनलोड करें")}
                </a>
              )}
            </div>

            {result && result.claims.length > 0 && (
              <div className="border border-border rounded-lg divide-y divide-border max-h-64 overflow-y-auto">
                {result.claims.map((claim) => (
                  <div key={claim.claim_id} className="p-3 text-xs">
                    <div className="flex justify-between items-center mb-1">
                      <span className="text-white font-medium">{claim.farmer_name}</span>
                      <span className="text-zinc-500">{claim.crop_type}</span>
                    </div>
                    <div className="flex justify-between text-zinc-500">
                      <span>{claim.village}</span>
                      <span>{claim.confidence_score}% confidence</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <button
              onClick={onClose}
              className="py-2.5 rounded-xl font-semibold bg-zinc-800 text-white hover:bg-zinc-700 transition-colors"
            >
              {t("Done", "हो गया")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Incident type → colour mapping (used for circle fill + legend) ────────────
const INCIDENT_COLORS: Record<string, string> = {
  "Flood":         "#3b82f6",
  "Inundation":    "#3b82f6",
  "Drought":       "#f59e0b",
  "Pest Outbreak": "#10b981",
  "Hail":          "#a78bfa",
  "Fire":          "#ef4444",
  "Frost":         "#67e8f9",
  "Cyclone":       "#f97316",
  "Landslide":     "#92400e",
  "Unknown":       "#94a3b8",
};

function getIncidentColor(incident: string): string {
  for (const [key, color] of Object.entries(INCIDENT_COLORS)) {
    if (incident.toLowerCase().includes(key.toLowerCase())) return color;
  }
  return "#94a3b8";
}

// Logarithmic-ish radius: 1 report → 14px, 5 → 24px, 20 → 40px, 100+ → 58px
function clusterRadius(count: number): number {
  return Math.min(14 + Math.log2(count + 1) * 9, 58);
}

// Inline raster style — no remote JSON download needed, works on any network
const DARK_RASTER_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    "carto-dark": {
      type: "raster",
      tiles: [
        "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
        "https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
        "https://c.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
      ],
      tileSize: 256,
      attribution: "&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a> contributors &copy; <a href='https://carto.com/'>CARTO</a>",
    },
  },
  layers: [
    {
      id: "carto-dark-layer",
      type: "raster",
      source: "carto-dark",
      minzoom: 0,
      maxzoom: 20,
    },
  ],
};

function ClusteredMapComponent({ clusters }: { clusters: GeoCluster[] }) {
  const t = useText();
  const mapContainer = useRef<HTMLDivElement>(null);
  const map          = useRef<maplibregl.Map | null>(null);
  const markersRef   = useRef<maplibregl.Marker[]>([]);

  // ── Init map once ────────────────────────────────────────────────────────
  useEffect(() => {
    if (map.current || !mapContainer.current) return;

    map.current = new maplibregl.Map({
      container: mapContainer.current,
      style: DARK_RASTER_STYLE,
      center: [78.9629, 22.5937], // Centre of India
      zoom: 4.5,
    });
    map.current.addControl(new maplibregl.NavigationControl(), "bottom-right");
  }, []);

  // ── Rebuild markers whenever clusters change ──────────────────────────────
  useEffect(() => {
    const m = map.current;
    if (!m) return;

    // Clear previous markers
    markersRef.current.forEach(mk => mk.remove());
    markersRef.current = [];

    if (clusters.length === 0) return;

    const renderMarkers = () => {
      clusters.forEach(cluster => {
        const color  = getIncidentColor(cluster.dominant_incident_type);
        const radius = clusterRadius(cluster.report_count);   // px
        const size   = radius * 2;

        // Cluster circle element — colored, sized, count label inside
        const el = document.createElement("div");
        el.style.cssText = [
          `width:${size}px`,
          `height:${size}px`,
          "border-radius:50%",
          `background:${color}`,
          "opacity:0.88",
          "border:2.5px solid rgba(255,255,255,0.45)",
          "display:flex",
          "align-items:center",
          "justify-content:center",
          "cursor:pointer",
          `box-shadow:0 0 0 5px ${color}30,0 4px 12px rgba(0,0,0,0.5)`,
          `font-size:${Math.max(10, Math.round(radius * 0.42))}px`,
          "font-weight:700",
          "color:#fff",
          "font-family:Inter,system-ui,sans-serif",
          "text-shadow:0 1px 3px rgba(0,0,0,0.6)",
          "user-select:none",
          "transition:transform 0.15s ease,box-shadow 0.15s ease",
        ].join(";");
        el.textContent = String(cluster.report_count);

        el.addEventListener("mouseenter", () => {
          el.style.transform = "scale(1.12)";
        });
        el.addEventListener("mouseleave", () => {
          el.style.transform = "scale(1)";
        });

        // Build popup HTML from cluster object directly
        const popupProps = {
          village:                cluster.village,
          district:               cluster.district,
          report_count:           cluster.report_count,
          dominant_incident_type: cluster.dominant_incident_type,
          avg_confidence_score:   cluster.avg_confidence_score,
          color,
          rainfall_mm:            cluster.weather.rainfall_mm,
          max_temperature:        cluster.weather.max_temperature,
          wind_speed_kmh:         cluster.weather.wind_speed_kmh,
          anomaly_score:          cluster.weather.anomaly_score,
          correlation_narrative:  cluster.weather.correlation_narrative,
        };

        const popup = new maplibregl.Popup({
          closeButton:  true,
          closeOnClick: false,
          className:    "fasal-popup",
          maxWidth:     "340px",
          offset:       radius + 4,
        }).setHTML(buildPopupHTML(popupProps));

        const marker = new maplibregl.Marker({ element: el, anchor: "center" })
          .setLngLat([cluster.lng, cluster.lat])
          .setPopup(popup)
          .addTo(m);

        markersRef.current.push(marker);
      });
    };

    // If the map style is already loaded, render immediately.
    // Otherwise wait for the load event (fires once per map instance).
    if (m.loaded()) {
      renderMarkers();
    } else {
      m.once("load", renderMarkers);
    }

    // Cleanup: remove markers if component unmounts or clusters changes again
    return () => {
      markersRef.current.forEach(mk => mk.remove());
      markersRef.current = [];
    };
  }, [clusters]);

  return (
    <div className="absolute inset-0 z-0">
      <div ref={mapContainer} className="w-full h-full" />

      {/* Legend */}
      <div className="absolute top-4 right-4 z-10 bg-zinc-900/90 backdrop-blur-md border border-zinc-700 rounded-2xl p-4 shadow-2xl text-xs min-w-[190px]">
        <p className="text-zinc-300 font-semibold mb-3 flex items-center gap-2">
          <Layers size={14} /> {t("Incident Type", "घटना का प्रकार")}
        </p>
        {Object.entries(INCIDENT_COLORS).filter(([k]) => k !== "Unknown" && k !== "Inundation").map(([type, color]) => (
          <div key={type} className="flex items-center gap-2 mb-1.5">
            <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: color }} />
            <span className="text-zinc-400">{type}</span>
          </div>
        ))}
        <hr className="border-zinc-700 my-3" />
        <p className="text-zinc-300 font-semibold mb-2">{t("Cluster Size", "समूह का आकार")}</p>
        {([[1, 14], [5, 22], [20, 32]] as [number, number][]).map(([n, r]) => (
          <div key={n} className="flex items-center gap-2 mb-1.5">
            <span
              className="rounded-full shrink-0 bg-zinc-500"
              style={{ width: r, height: r, minWidth: r }}
            />
            <span className="text-zinc-400">{n === 1 ? "1 report" : n === 5 ? "≈5 reports" : "20+ reports"}</span>
          </div>
        ))}
      </div>

      {/* No data notice */}
      {clusters.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="bg-zinc-900/80 border border-zinc-700 rounded-2xl px-6 py-4 text-center">
            <MapPin size={32} className="text-zinc-600 mx-auto mb-2" />
            <p className="text-zinc-400 text-sm">{t("No cluster data yet.", "समूह की जानकारी उपलब्ध नहीं है।")}</p>
            <p className="text-zinc-600 text-xs mt-1">{t("Submit reports to see the map populate.", "नक्शे पर जानकारी के लिए रिपोर्ट भेजें।")}</p>
          </div>
        </div>
      )}
    </div>
  );
}



type PopupData = Omit<GeoCluster, "cluster_id" | "lat" | "lng" | "weather"> &
  Omit<WeatherSummary, "event_type"> & { color: string };

function buildPopupHTML(p: PopupData): string {
  const escape = (value: string) => {
    const span = document.createElement("span");
    span.textContent = value;
    return span.innerHTML;
  };
  const narrativeColor =
    p.correlation_narrative?.includes("strong") ? "#10b981" :
    p.correlation_narrative?.includes("Moderate") ? "#f59e0b" : "#f87171";

  const confColor = p.avg_confidence_score >= 75 ? "#10b981" :
                    p.avg_confidence_score >= 45 ? "#f59e0b" : "#f87171";

  const confBar = Math.round(p.avg_confidence_score ?? 0);

  return `
    <div style="font-family: 'Inter', sans-serif; color: #e4e4e7; padding: 2px;">
      <div style="margin-bottom:10px;">
        <div style="font-size:15px; font-weight:700; color:#fff; margin-bottom:2px;">
          ${escape(p.village)}, ${escape(p.district)}
        </div>
        <div style="font-size:11px; color:#71717a;">GIS Cluster Summary</div>
      </div>

      <div style="display:flex; gap:8px; margin-bottom:10px; flex-wrap:wrap;">
        <span style="background:#1c1c27; border:1px solid #3f3f46; border-radius:6px; padding:3px 8px; font-size:11px; color:#a1a1aa;">
          📋 ${p.report_count} report${p.report_count !== 1 ? "s" : ""}
        </span>
        <span style="background:${p.color}22; border:1px solid ${p.color}55; border-radius:6px; padding:3px 8px; font-size:11px; color:${p.color};">
          ${escape(p.dominant_incident_type)}
        </span>
      </div>

      <div style="margin-bottom:10px;">
        <div style="display:flex; justify-content:space-between; font-size:11px; color:#a1a1aa; margin-bottom:4px;">
          <span>Avg Evidence score</span>
          <span style="color:${confColor}; font-weight:700;">${confBar}%</span>
        </div>
        <div style="height:5px; background:#27272a; border-radius:99px; overflow:hidden;">
          <div style="height:100%; width:${confBar}%; background:${confColor}; border-radius:99px; transition:width 0.6s;"></div>
        </div>
      </div>

      <div style="background:#18181b; border-radius:10px; padding:10px; margin-bottom:10px; border:1px solid #27272a;">
        <div style="font-size:11px; color:#71717a; margin-bottom:6px; font-weight:600; text-transform:uppercase; letter-spacing:0.05em;">Weather Data</div>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:4px; font-size:11px;">
          <span style="color:#a1a1aa;">🌧 Rainfall</span>
          <span style="color:#e4e4e7; text-align:right;">${p.rainfall_mm != null ? p.rainfall_mm.toFixed(1) + "mm" : "—"}</span>
          <span style="color:#a1a1aa;">🌡 Max Temp</span>
          <span style="color:#e4e4e7; text-align:right;">${p.max_temperature != null ? p.max_temperature.toFixed(1) + "°C" : "—"}</span>
          <span style="color:#a1a1aa;">💨 Wind</span>
          <span style="color:#e4e4e7; text-align:right;">${p.wind_speed_kmh != null ? p.wind_speed_kmh.toFixed(1) + " km/h" : "—"}</span>
          <span style="color:#a1a1aa;">📊 Anomaly</span>
          <span style="color:#e4e4e7; text-align:right;">${p.anomaly_score != null ? p.anomaly_score.toFixed(0) + "%" : "—"}</span>
        </div>
      </div>

      <div style="background:#18181b; border-radius:10px; padding:10px; border:1px solid ${narrativeColor}44;">
        <div style="font-size:10px; color:${narrativeColor}; font-weight:700; margin-bottom:4px; text-transform:uppercase; letter-spacing:0.05em;">Weather Causality</div>
        <div style="font-size:11px; color:#d4d4d8; line-height:1.5;">${escape(p.correlation_narrative)}</div>
      </div>
    </div>
  `;
}
