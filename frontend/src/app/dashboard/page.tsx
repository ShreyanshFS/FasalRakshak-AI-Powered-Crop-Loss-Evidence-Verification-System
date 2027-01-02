"use client";

import { useState, useEffect, useRef } from "react";
import { Search, Map as MapIcon, List, CheckCircle2, XCircle, AlertTriangle, CloudRain, Fingerprint, Activity, Clock, Loader2, MapPin, Layers } from "lucide-react";
import { SignOut } from "@/components/AccountGate";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiService, GeoCluster, hasCertificate, WeatherSummary } from "@/lib/api";
import { identity } from "@/lib/session";
import { CertificateButton } from "@/components/CertificateButton";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

export default function OfficialDashboard() {
  const [activeTab, setActiveTab] = useState<"map" | "list">("list");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const [remarks, setRemarks] = useState("");
  const [search, setSearch] = useState("");
  const [isAdmin] = useState(() => identity()?.role === "admin");
  const queryClient = useQueryClient();

  // Fetch Reports — only after official token is confirmed
  const { data: reports, isLoading, isError, error } = useQuery({
    queryKey: ["reports"],
    queryFn: () => apiService.getReports(),
    refetchInterval: q => q.state.data?.some(r => r.status === "submitted") ? 5000 : false,
    retry: false,
  });

  // Fetch GIS cluster summary — independent query, powers the map tab
  const { data: geoClusters } = useQuery({
    queryKey: ["geo-summary"],
    queryFn: () => apiService.getGeoSummary(),
    retry: false,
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

  const needle = search.trim().toLowerCase();
  const visibleReports = reports?.filter((r) =>
    [r.farmer_name, r.farmer_phone, r.village, r.district, r.crop_type, r.incident_type, r.status.replaceAll("_", " "), r.id]
      .some((value) => value.toLowerCase().includes(needle)));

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
    <div className="flex h-screen bg-background text-foreground overflow-hidden">
      {/* LEFT SIDEBAR: Inbox */}
      <aside className="w-96 border-r border-border bg-card flex flex-col z-10 shadow-2xl relative">
        <div className="p-6 border-b border-border">
          <div className="float-right flex items-center gap-3">
            {isAdmin && <Link href="/dashboard/admin" className="text-xs text-primary hover:text-emerald-300">Admin</Link>}
            <SignOut />
          </div>
          <Link href="/" className="font-display font-bold text-xl text-white mb-6 block">
            Fasal<span className="text-primary">Rakshak</span> HQ
          </Link>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" size={18} />
            <input 
              type="text" 
              placeholder="Search reports or farmers..." 
              aria-label="Search reports or farmers"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full bg-input border border-border rounded-lg pl-10 pr-4 py-2.5 text-sm text-white focus:ring-2 focus:ring-primary outline-none"
            />
          </div>
          <div className="flex gap-2 mt-4 p-1 bg-zinc-900 rounded-lg">
            <button 
              onClick={() => setActiveTab("list")}
              className={`flex-1 flex items-center justify-center gap-2 py-1.5 text-sm font-medium rounded-md transition-colors ${activeTab === "list" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-white"}`}
            >
              <List size={16} /> Inbox
            </button>
            <button 
              onClick={() => setActiveTab("map")}
              className={`flex-1 flex items-center justify-center gap-2 py-1.5 text-sm font-medium rounded-md transition-colors ${activeTab === "map" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-white"}`}
            >
              <MapIcon size={16} /> GIS Map
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {isLoading ? (
            <div className="flex justify-center p-8 text-zinc-500"><Loader2 className="animate-spin" /></div>
          ) : isError ? (
            <div className="p-4 text-center">
              <AlertTriangle className="text-red-500 mx-auto mb-2" size={24} />
              <p className="text-red-400 text-sm">{error?.message || "Failed to load reports."}</p>
            </div>
          ) : visibleReports?.map((report) => (
            <div 
              key={report.id}
              onClick={() => setSelectedReportId(report.id)}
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
                    {report.confidence_score}% evidence score
                    <small className="block text-amber-300">{report.confidence_score_label}</small>
                  </span>
                </div>
              </div>
            </div>
          ))}
          {visibleReports?.length === 0 && <p className="text-center text-zinc-500 py-8">No reports found.</p>}
        </div>
      </aside>

      {/* MAIN CONTENT AREA */}
      <main className="flex-1 relative flex bg-zinc-950">
        
        {activeTab === "map" && (
          <ClusteredMapComponent clusters={geoClusters || []} />
        )}

        {/* EVIDENCE INTELLIGENCE DRAWER */}
        {selectedReport && (
          <div className="w-full max-w-4xl mx-auto p-8 z-10 flex flex-col gap-6 overflow-y-auto backdrop-blur-sm bg-background/80 m-4 rounded-2xl border border-border shadow-2xl">
            <header className="flex items-start justify-between">
              <div>
                <h2 className="text-3xl font-display font-bold text-white mb-2">Claim ID: <span className="text-zinc-500 font-mono text-xl">{selectedReport.id.split('-')[0]}</span></h2>
                <p className="text-zinc-400 flex items-center gap-2 text-sm">
                  <MapPin size={14} /> {selectedReport.village}, {selectedReport.district} 
                  <span className="text-zinc-600 font-mono">({selectedReport.location.lat.toFixed(4)}, {selectedReport.location.lng.toFixed(4)})</span>
                </p>
                <p className="text-zinc-400 text-sm mt-1">Incident: {selectedReport.incident_type}</p>
                {selectedReport.description && (
                  <p className="text-zinc-300 text-sm mt-2 max-w-prose whitespace-pre-wrap">{selectedReport.description}</p>
                )}
              </div>
              <div className="flex flex-col items-end gap-2">
                <div className="flex gap-2">
                  <button 
                    onClick={() => handleStatusUpdate("verified")}
                    disabled={mutation.isPending || selectedReport.status === "submitted"}
                    className="flex items-center gap-2 px-5 py-2 rounded-xl font-semibold bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20 transition-colors border border-emerald-500/20 disabled:opacity-50"
                  >
                    <CheckCircle2 size={16} /> Approve
                  </button>
                  <button 
                    onClick={() => handleStatusUpdate("rejected")}
                    disabled={mutation.isPending || selectedReport.status === "submitted"}
                    className="flex items-center gap-2 px-5 py-2 rounded-xl font-semibold bg-red-500/10 text-red-500 hover:bg-red-500/20 transition-colors border border-red-500/20 disabled:opacity-50"
                  >
                    <XCircle size={16} /> Reject
                  </button>
                </div>
                <input 
                  type="text" 
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder="Audit remarks (optional)" 
                  className="bg-input border border-border text-xs text-white rounded px-3 py-1.5 w-full outline-none focus:border-primary"
                />
                {mutation.isError && (
                  <p role="alert" className="text-xs text-red-400">The decision was not saved. Try again.</p>
                )}
                {hasCertificate(selectedReport.status) && <CertificateButton reportId={selectedReport.id} />}
              </div>
            </header>

            <div className="grid grid-cols-3 gap-6">
              {/* Evidence Photo */}
              <div className="col-span-2 bg-card rounded-2xl p-2 aspect-[4/3] relative overflow-hidden flex items-center justify-center border border-border">
                {selectedReport.evidence_image_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={selectedReport.evidence_image_url} alt="Crop Evidence" className="w-full h-full object-cover rounded-xl" />
                ) : (
                  <p className="text-zinc-500 text-sm">Photo unavailable</p>
                )}
              </div>

              {/* AI Score Breakdown */}
              <div className="col-span-1 flex flex-col gap-4">
                <div className="bg-card p-6 rounded-2xl border-t-4 border-t-primary shadow-xl">
                  <h3 className="text-zinc-400 text-sm font-medium mb-1">Evidence Score</h3>
                  <div className="text-5xl font-display font-bold text-white mb-4">
                    <p className="text-xs text-amber-300 mb-2">{selectedReport.confidence_score_label}</p>
                    {selectedReport.confidence_score}<span className="text-xl text-zinc-500">%</span>
                  </div>
                  
                  {selectedReport.ai_assessment ? (
                    <div className="space-y-4">
                      {selectedReport.ai_assessment.damage_percentage !== null && <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="text-zinc-400 text-ellipsis overflow-hidden whitespace-nowrap max-w-[120px]">{selectedReport.ai_assessment.damage_type} (CV)</span>
                          <span className="text-emerald-400">{selectedReport.ai_assessment.damage_percentage}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-800 rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-400 transition-all duration-1000" style={{ width: `${selectedReport.ai_assessment.damage_percentage}%` }} />
                        </div>
                      </div>}
                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="text-zinc-400 flex items-center gap-1"><CloudRain size={12}/> Weather Match</span>
                          <span className="text-emerald-400">{selectedReport.ai_assessment.weather_correlation}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-800 rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-400 transition-all duration-1000" style={{ width: `${selectedReport.ai_assessment.weather_correlation}%` }} />
                        </div>
                      </div>
                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="text-zinc-400 flex items-center gap-1"><Fingerprint size={12}/> Quality (Blur)</span>
                          <span className="text-emerald-400">{selectedReport.ai_assessment.quality_score}%</span>
                        </div>
                        <div className="h-1.5 w-full bg-zinc-800 rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-400 transition-all duration-1000" style={{ width: `${selectedReport.ai_assessment.quality_score}%` }} />
                        </div>
                      </div>
                    </div>
                  ) : selectedReport.status !== "submitted" ? (
                    <p className="text-xs text-warning">Automatic checks are not available for this claim. Review it by hand.</p>
                  ) : (
                    <p className="text-xs text-zinc-500 animate-pulse flex items-center gap-2"><Loader2 size={12} className="animate-spin" /> AI Processing pending...</p>
                  )}
                </div>

                <div className="bg-card p-6 rounded-2xl flex-1 shadow-xl overflow-y-auto">
                  <h3 className="text-zinc-400 text-sm font-medium mb-4">Integrity Flags</h3>
                  
                  {selectedReport.ai_assessment && selectedReport.anomaly_flags.length === 0 ? (
                    <div className="flex items-start gap-3 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
                      <CheckCircle2 size={18} className="shrink-0 mt-0.5" />
                      <p className="text-xs leading-relaxed">No problems found by the automatic checks.</p>
                    </div>
                  ) : (
                    selectedReport.anomaly_flags.map((flag, i) => (
                      <div key={i} className={`flex items-start gap-3 p-3 rounded-lg border mb-3 ${
                        flag.severity === 'critical' ? 'bg-red-500/10 border-red-500/20 text-red-500' :
                        'bg-warning/10 border-warning/20 text-warning'
                      }`}>
                        <AlertTriangle size={18} className="shrink-0 mt-0.5" />
                        <div>
                          <p className="text-xs font-bold uppercase tracking-wider mb-1">{flag.flag_type.replaceAll("_", " ")}</p>
                          <p className="text-xs leading-relaxed opacity-90">{flag.reason}</p>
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
            <p>Select a report from the inbox to begin verification</p>
          </div>
        )}
      </main>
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

// Free OpenStreetMap vector tiles that need no API key: https://openfreemap.org
const MAP_STYLE = "https://tiles.openfreemap.org/styles/dark";

// Copied into public/ by scripts/copy-map-worker.mjs
maplibregl.setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

function ClusteredMapComponent({ clusters }: { clusters: GeoCluster[] }) {
  const mapContainer = useRef<HTMLDivElement>(null);
  const map          = useRef<maplibregl.Map | null>(null);
  const markersRef   = useRef<maplibregl.Marker[]>([]);

  // ── Init map once ────────────────────────────────────────────────────────
  useEffect(() => {
    if (map.current || !mapContainer.current) return;

    map.current = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLE,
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
          confidence_score_label: cluster.confidence_score_label,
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

    // Markers do not need the map tiles, so claims show even if the tiles fail to load.
    renderMarkers();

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
          <Layers size={14} /> Incident Type
        </p>
        {Object.entries(INCIDENT_COLORS).filter(([k]) => k !== "Unknown" && k !== "Inundation").map(([type, color]) => (
          <div key={type} className="flex items-center gap-2 mb-1.5">
            <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: color }} />
            <span className="text-zinc-400">{type}</span>
          </div>
        ))}
        <hr className="border-zinc-700 my-3" />
        <p className="text-zinc-300 font-semibold mb-2">Cluster Size</p>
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
            <p className="text-zinc-400 text-sm">No cluster data yet.</p>
            <p className="text-zinc-600 text-xs mt-1">Submit reports to see the map populate.</p>
          </div>
        </div>
      )}
    </div>
  );
}



type Popup = Omit<GeoCluster, "cluster_id" | "lat" | "lng" | "weather"> &
  Omit<WeatherSummary, "event_type"> & { color: string };

function buildPopupHTML(p: Popup): string {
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
          ${p.village}, ${p.district}
        </div>
        <div style="font-size:11px; color:#71717a;">GIS Cluster Summary</div>
      </div>

      <div style="display:flex; gap:8px; margin-bottom:10px; flex-wrap:wrap;">
        <span style="background:#1c1c27; border:1px solid #3f3f46; border-radius:6px; padding:3px 8px; font-size:11px; color:#a1a1aa;">
          📋 ${p.report_count} report${p.report_count !== 1 ? "s" : ""}
        </span>
        <span style="background:${p.color}22; border:1px solid ${p.color}55; border-radius:6px; padding:3px 8px; font-size:11px; color:${p.color};">
          ${p.dominant_incident_type}
        </span>
      </div>

      <div style="margin-bottom:10px;">
        <div style="display:flex; justify-content:space-between; font-size:11px; color:#a1a1aa; margin-bottom:4px;">
          <span>Avg evidence score<br/>${p.confidence_score_label}</span>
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
        <div style="font-size:11px; color:#d4d4d8; line-height:1.5;">${p.correlation_narrative}</div>
      </div>
    </div>
  `;
}
