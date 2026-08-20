"use client";

import { useState, useRef, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { Camera, MapPin, UploadCloud, AlertCircle, CheckCircle2, WifiOff, RefreshCcw } from "lucide-react";
import Link from "next/link";
import { api, apiService } from "@/lib/api";
import { saveOfflineReport, getOfflineReports, removeOfflineReport } from "@/lib/db";

export default function FarmerPortal() {
  const searchParams = useSearchParams();
  // Phase 6.4 — set when arriving from a weather-triggered draft claim
  // (claims/page.tsx's DraftClaimCard links here as /farmer?draft_id=...).
  const draftId = searchParams.get("draft_id");

  const [step, setStep] = useState(1);
  const [isLocating, setIsLocating] = useState(false);
  const [isOnline, setIsOnline] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [pendingSync, setPendingSync] = useState(0);
  const [authReady, setAuthReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  // Form State
  const [cropType, setCropType] = useState("Wheat");
  const [incidentType, setIncidentType] = useState("Flood");
  const [location, setLocation] = useState<{ lat: number; lng: number } | null>(null);
  const [geocodeData, setGeocodeData] = useState<{ village: string; district: string; state: string } | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    // Check initial online status
    setIsOnline(navigator.onLine);
    checkPendingSync();

    const handleOnline = () => {
      setIsOnline(true);
      syncOfflineReports();
    };
    const handleOffline = () => setIsOnline(false);

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    
    // Auto-login for demo purposes
    const performAutoLogin = async () => {
      const DEMO_PHONE = "demo_farmer_001";
      const DEMO_PASS  = "farmer123";
      try {
        console.log("[DIAG] Attempting auto-login with phone:", DEMO_PHONE);
        const loginResult = await apiService.login(DEMO_PHONE, "farmer", DEMO_PASS);
        console.log("[DIAG] Login SUCCESS — role:", loginResult.role);
      } catch (loginErr: any) {
        const status = loginErr?.response?.status;
        // 401 = wrong password or user doesn't exist yet — try to register then login
        // 409 won't appear here (login doesn't return 409), so always attempt registration
        console.log("[DIAG] Login failed (status:", status, "), attempting registration...");
        try {
          await api.post("/auth/register", {
            name: "Demo Farmer",
            phone: DEMO_PHONE,
            password: DEMO_PASS,
            role: "farmer",
            language: "en",
          });
        } catch (regErr: any) {
          // 409 = user already exists — that's fine, just proceed to login below
          if (regErr?.response?.status !== 409) {
            console.error("[DIAG] Registration failed with unexpected error:", regErr?.response?.status, regErr?.message);
          } else {
            console.log("[DIAG] User already exists (409), proceeding to login...");
          }
        }
        // Always attempt login after register (whether 201 or 409)
        try {
          const loginResult2 = await apiService.login(DEMO_PHONE, "farmer", DEMO_PASS);
          console.log("[DIAG] Post-register login SUCCESS — role:", loginResult2.role);
        } catch (finalErr) {
          console.error("[DIAG] Login after register FAILED:", finalErr);
          setAuthError("Could not authenticate. Backend may be unreachable.");
        }
      } finally {
        setAuthReady(true);
      }
    };
    performAutoLogin().then(() => {
      if (navigator.onLine) {
        syncOfflineReports();
      }
    });

    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  const checkPendingSync = async () => {
    const offlineReports = await getOfflineReports();
    setPendingSync(offlineReports.length);
  };

  const requestLocation = () => {
    setIsLocating(true);
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          const lat = pos.coords.latitude;
          const lng = pos.coords.longitude;
          setLocation({ lat, lng });

          try {
            const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}`);
            const data = await res.json();
            
            setGeocodeData({
              village: data.address.village || data.address.town || data.address.city || "Unknown Location",
              district: data.address.county || data.address.state_district || "Unknown District",
              state: data.address.state || "Unknown State"
            });
          } catch (error) {
            console.error("Geocoding failed", error);
            setGeocodeData({ village: "Demo Village", district: "Karnal", state: "Haryana" });
          }

          setIsLocating(false);
        },
        (err) => {
          console.error(err);
          alert("Could not get location. Please enable GPS permissions.");
          setIsLocating(false);
        },
        { enableHighAccuracy: true }
      );
    } else {
      alert("Geolocation is not supported by your browser.");
      setIsLocating(false);
    }
  };

  const handleImageCapture = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setImageFile(file);
      setPreviewUrl(URL.createObjectURL(file));
    }
  };

  const syncOfflineReports = async () => {
    if (!navigator.onLine) return;
    const offlineReports = await getOfflineReports();
    
    for (const report of offlineReports) {
      try {
        const formData = new FormData();
        formData.append("crop_type", report.crop_type);
        formData.append("incident_type", report.incident_type);
        formData.append("village", report.village);
        formData.append("district", report.district);
        formData.append("state", report.state);
        formData.append("lat", report.lat.toString());
        formData.append("lng", report.lng.toString());
        formData.append("incident_time", report.incident_time);
        if (report.draft_id) {
          formData.append("draft_id", report.draft_id);
        }
        
        // Reconstruct File from ArrayBuffer
        const file = new File([report.file_buffer], "evidence.jpg", { type: report.file_type });
        formData.append("file", file);

        await apiService.submitReport(formData);
        await removeOfflineReport(report.id);
      } catch (error) {
        console.error("Failed to sync report:", report.id, error);
      }
    }
    checkPendingSync();
  };

  const handleSubmit = async () => {
    if (!location || !imageFile || !geocodeData) {
      alert("Location data is missing. Please ensure GPS is enabled.");
      return;
    }
    setIsSubmitting(true);

    try {
      const now = new Date().toISOString();
      const { village, district, state } = geocodeData;

      if (isOnline) {
        const formData = new FormData();
        formData.append("crop_type", cropType);
        formData.append("incident_type", incidentType);
        formData.append("village", village);
        formData.append("district", district);
        formData.append("state", state);
        formData.append("lat", location.lat.toString());
        formData.append("lng", location.lng.toString());
        formData.append("incident_time", now);
        formData.append("file", imageFile);
        if (draftId) {
          formData.append("draft_id", draftId);
        }

        await apiService.submitReport(formData);
      } else {
        // Save to IndexedDB
        const buffer = await imageFile.arrayBuffer();
        await saveOfflineReport({
          id: crypto.randomUUID(),
          draft_id: draftId,
          crop_type: cropType,
          incident_type: incidentType,
          village, district, state,
          lat: location.lat,
          lng: location.lng,
          incident_time: now,
          description: "",
          file_buffer: buffer,
          file_type: imageFile.type,
          timestamp: Date.now()
        });
        checkPendingSync();
      }

      setStep(3);
    } catch (error) {
      console.error(error);
      alert("An error occurred while submitting the report.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-background flex flex-col w-full md:max-w-7xl mx-auto border-x border-border shadow-2xl relative">
      <header className="p-4 border-b border-border bg-card/80 backdrop-blur-md sticky top-0 z-10 flex justify-between items-center">
        <h1 className="font-display font-semibold text-lg text-primary">FasalRakshak</h1>
        <div className="flex items-center gap-4">
          {!isOnline && <WifiOff size={16} className="text-warning" />}
          {pendingSync > 0 && (
            <span className="flex items-center gap-1 text-xs text-amber-500 bg-amber-500/10 px-2 py-1 rounded-full">
              <RefreshCcw size={12} /> {pendingSync} queued
            </span>
          )}
          <Link href="/farmer/claims" className="text-xs font-medium text-emerald-400 hover:text-emerald-300">My Claims</Link>
          <Link href="/" className="text-xs text-zinc-400 hover:text-white">Exit</Link>
        </div>
      </header>

      <div className="flex-1 p-6 flex flex-col gap-6 overflow-y-auto">
        <div className="flex items-center gap-2 mb-4">
          <div className="flex-1 h-2 bg-primary rounded-full" />
          <div className={`flex-1 h-2 rounded-full ${step > 1 ? "bg-primary" : "bg-zinc-800"}`} />
          <div className={`flex-1 h-2 rounded-full ${step > 2 ? "bg-primary" : "bg-zinc-800"}`} />
        </div>

        <h2 className="text-2xl font-display font-bold text-white">
          Report Crop Loss
        </h2>

        {draftId && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-400 text-sm">
            <AlertCircle size={16} />
            Confirming a weather-detected draft claim — add your photo and GPS to submit it.
          </div>
        )}

        {step === 1 && (
          <div className="space-y-6 flex-1 flex flex-col animate-in fade-in slide-in-from-bottom-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-zinc-300">Select Crop</label>
              <select 
                value={cropType}
                onChange={(e) => setCropType(e.target.value)}
                className="w-full bg-input border border-border rounded-xl p-4 text-white appearance-none outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              >
                <option value="Wheat">Wheat</option>
                <option value="Rice">Rice / Paddy</option>
                <option value="Cotton">Cotton</option>
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-zinc-300">Incident Type</label>
              <select 
                value={incidentType}
                onChange={(e) => setIncidentType(e.target.value)}
                className="w-full bg-input border border-border rounded-xl p-4 text-white appearance-none outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              >
                <option value="Flood">Flood</option>
                <option value="Drought">Drought</option>
                <option value="Pest Outbreak">Pest Outbreak</option>
                <option value="Hail">Hail</option>
                <option value="Fire">Fire</option>
                <option value="Frost">Frost</option>
                <option value="Cyclone">Cyclone</option>
                <option value="Landslide">Landslide</option>
              </select>
            </div>
            
            <button 
              type="button"
              onClick={() => { console.log("[DIAG] Next Step clicked — current step:", step); setStep(2); }}
              className="mt-auto w-full bg-primary hover:bg-emerald-400 text-primary-foreground font-semibold py-4 rounded-xl transition-colors"
            >
              Next Step
            </button>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-6 flex-1 flex flex-col animate-in fade-in slide-in-from-right-4">
            <input 
              type="file" 
              accept="image/*" 
              capture="environment" 
              className="hidden" 
              ref={fileInputRef} 
              onChange={handleImageCapture} 
            />
            
            {!previewUrl ? (
              <div 
                onClick={() => fileInputRef.current?.click()}
                className="glass p-6 rounded-xl flex flex-col items-center justify-center text-center gap-4 h-64 border-dashed border-2 border-zinc-700 hover:border-primary/50 transition-colors cursor-pointer"
              >
                <div className="w-16 h-16 rounded-full bg-primary/20 flex items-center justify-center text-primary">
                  <Camera size={32} />
                </div>
                <div>
                  <p className="text-white font-medium">Capture Evidence</p>
                  <p className="text-sm text-zinc-400 mt-1">Take a clear, well-lit photo of the damaged crop area.</p>
                </div>
              </div>
            ) : (
              <div className="relative h-64 rounded-xl overflow-hidden border border-border group cursor-pointer" onClick={() => fileInputRef.current?.click()}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={previewUrl} alt="Evidence" className="w-full h-full object-cover" />
                <div className="absolute inset-0 bg-black/50 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                  <p className="text-white font-medium flex items-center gap-2"><Camera size={18}/> Retake Photo</p>
                </div>
              </div>
            )}

            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 rounded-xl bg-zinc-900 border border-border">
                <div className="flex items-center gap-3">
                  <MapPin className={location ? "text-primary" : "text-zinc-500"} />
                  <div>
                    <p className="text-sm font-medium text-white">GPS Location</p>
                    <p className="text-xs text-zinc-400">
                      {location ? `${location.lat.toFixed(5)}, ${location.lng.toFixed(5)}` : "Required for verification"}
                    </p>
                  </div>
                </div>
                {!location && (
                  <button 
                    onClick={requestLocation}
                    disabled={isLocating}
                    className="text-xs bg-zinc-800 hover:bg-zinc-700 text-white px-3 py-2 rounded-lg transition-colors"
                  >
                    {isLocating ? "Locating..." : "Get GPS"}
                  </button>
                )}
                {location && <CheckCircle2 className="text-primary" size={20} />}
              </div>
            </div>

            <div className="flex gap-4 mt-auto">
              <button 
                onClick={() => setStep(1)}
                className="w-1/3 bg-zinc-800 hover:bg-zinc-700 text-white font-semibold py-4 rounded-xl transition-colors"
              >
                Back
              </button>
              <button 
                onClick={handleSubmit}
                disabled={!location || !geocodeData || !imageFile || isSubmitting}
                className="w-2/3 bg-primary hover:bg-emerald-400 disabled:opacity-50 disabled:cursor-not-allowed text-primary-foreground font-semibold py-4 rounded-xl transition-colors flex items-center justify-center gap-2"
              >
                {isSubmitting ? "Submitting..." : isOnline ? "Submit Claim" : "Queue Offline"} 
                <UploadCloud size={18} />
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-6 flex-1 flex flex-col items-center justify-center text-center animate-in zoom-in-95">
            <div className={`w-24 h-24 rounded-full flex items-center justify-center mb-4 ${isOnline ? 'bg-primary/20 text-primary' : 'bg-warning/20 text-warning'}`}>
              <CheckCircle2 size={48} />
            </div>
            <h2 className="text-3xl font-display font-bold text-white">
              {isOnline ? "Claim Submitted!" : "Claim Queued Offline"}
            </h2>
            <p className="text-zinc-400">
              {isOnline 
                ? "Your evidence is being analyzed by our AI verification engine. You will be notified once the inspection is complete."
                : "Your claim has been securely saved to your device. It will automatically upload as soon as you regain internet connection."}
            </p>
            
            <button 
              onClick={() => {
                setStep(1);
                setImageFile(null);
                setPreviewUrl(null);
              }}
              className="mt-8 w-full bg-zinc-800 hover:bg-zinc-700 text-white font-semibold py-4 rounded-xl transition-colors"
            >
              Report Another Claim
            </button>
          </div>
        )}
      </div>
    </main>
  );
}
