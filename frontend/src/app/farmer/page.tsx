"use client";

import { Suspense, useState, useRef, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Camera, MapPin, UploadCloud, AlertCircle, CheckCircle2, WifiOff, RefreshCcw, Satellite } from "lucide-react";
import Link from "next/link";
import { countPendingOfflineClaims } from "@/lib/offline/db";
import { useOfflineClaimSubmit } from "@/lib/offline/useOfflineClaimSubmit";

export default function FarmerPortal() {
  return <Suspense fallback={<p>Loading...</p>}><ClaimForm /></Suspense>;
}

function ClaimForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // Phase 6.4 — set when arriving from a weather-triggered draft claim
  // (claims/page.tsx's DraftClaimCard links here as /farmer?draft_id=...).
  const draftId = searchParams.get("draft_id");
  const { submitClaim, isSubmitting } = useOfflineClaimSubmit();

  const [step, setStep] = useState(1);
  const [isLocating, setIsLocating] = useState(false);
  const [isOnline, setIsOnline] = useState(true);
  const [pendingSync, setPendingSync] = useState(0);
  const [authReady, setAuthReady] = useState(false);


  // Form State
  const [cropType, setCropType] = useState("Wheat");
  const [incidentType, setIncidentType] = useState("Flood");
  const [location, setLocation] = useState<{ lat: number; lng: number } | null>(null);
  const [geocodeData, setGeocodeData] = useState<{ village: string; district: string; state: string } | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  // Phase E — optional drone/multispectral capture. Separate from the
  // required ground photo above; farmer can skip this entirely.
  const [droneImageFile, setDroneImageFile] = useState<File | null>(null);
  const [dronePreviewUrl, setDronePreviewUrl] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const droneFileInputRef = useRef<HTMLInputElement>(null);

  const refreshPendingCount = async () => {
    const count = await countPendingOfflineClaims();
    setPendingSync(count);
  };

  useEffect(() => {
    // Check initial online status
    const timer = window.setTimeout(() => {
      setIsOnline(navigator.onLine);
      void refreshPendingCount();
      checkAuth();
    }, 0);

    const handleOnline = () => {
      setIsOnline(true);
      // Actual sync-on-reconnect is handled globally by the Phase 8 sync
      // engine (registered once in app/layout.tsx via registerSW.ts) —
      // this page only needs to refresh its own queued-count badge.
      refreshPendingCount();
    };
    const handleOffline = () => setIsOnline(false);

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    // Phase 5 — real auth gate. Replaces the old hardcoded demo auto-login.
    const checkAuth = () => {
      const token =
        typeof window !== "undefined" ? window.localStorage.getItem("access_token") : null;

      if (!token) {
        const redirectTarget = draftId ? `/farmer?draft_id=${draftId}` : "/farmer";
        router.replace(`/login?redirect=${encodeURIComponent(redirectTarget)}`);
        return;
      }

      setAuthReady(true);
    };
    return () => {
      clearTimeout(timer);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [draftId, router]);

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

  const handleDroneImageCapture = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setDroneImageFile(file);
      setDronePreviewUrl(URL.createObjectURL(file));
    }
  };

  const clearDroneImage = () => {
    setDroneImageFile(null);
    setDronePreviewUrl(null);
    if (droneFileInputRef.current) droneFileInputRef.current.value = "";
  };

  const handleSubmit = async () => {
    if (!location || !imageFile || !geocodeData) {
      alert("Location data is missing. Please ensure GPS is enabled.");
      return;
    }

    const { village, district, state } = geocodeData;
    const now = new Date().toISOString();

    const outcome = await submitClaim({
      cropType,
      incidentType,
      village,
      district,
      state,
      lat: location.lat,
      lng: location.lng,
      incidentTime: now,
      description: "",
      draftId,
      photo: imageFile,
      photoName: imageFile.name || "evidence.jpg",
      // Phase E — optional, undefined/null if farmer skipped drone capture.
      // NOTE: only reaches the backend on the ONLINE submit path today —
      // see the header comment in useOfflineClaimSubmit.ts for the
      // known offline-queue gap.
      droneImage: droneImageFile,
      droneImageName: droneImageFile?.name || "drone.jpg",
    });

    if (outcome.status === "error") {
      alert(outcome.message);
      return;
    }

    // "submitted" (sent immediately) and "queued" (saved for background
    // sync) both land the farmer on the same confirmation step — isOnline
    // still drives which message they see there.
    if (outcome.status === "queued") {
      refreshPendingCount();
    }
    setStep(3);
  };

  if (!authReady) {
    return (
      <main className="min-h-screen bg-background flex items-center justify-center">
        <p className="text-zinc-400 text-sm">
          Checking session...
        </p>
      </main>
    );
  }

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
              onClick={() => setStep(2)}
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

            {/* Phase E — optional drone/multispectral capture. Entirely
                skippable; ground photo above remains the only required one. */}
            <input
              type="file"
              accept="image/*"
              className="hidden"
              ref={droneFileInputRef}
              onChange={handleDroneImageCapture}
            />

            {!dronePreviewUrl ? (
              <button
                type="button"
                onClick={() => droneFileInputRef.current?.click()}
                className="flex items-center justify-center gap-2 p-4 rounded-xl border border-dashed border-zinc-700 hover:border-primary/50 transition-colors text-sm text-zinc-400 hover:text-zinc-200"
              >
                <Satellite size={16} />
                Add drone / multispectral photo (optional)
              </button>
            ) : (
              <div className="relative h-40 rounded-xl overflow-hidden border border-border group">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={dronePreviewUrl} alt="Drone evidence" className="w-full h-full object-cover" />
                <div className="absolute top-2 left-2 flex items-center gap-1 text-xs bg-black/60 text-white px-2 py-1 rounded-full">
                  <Satellite size={12} /> Drone photo attached
                </div>
                <button
                  type="button"
                  onClick={clearDroneImage}
                  className="absolute top-2 right-2 text-xs bg-black/60 hover:bg-black/80 text-white px-2 py-1 rounded-full transition-colors"
                >
                  Remove
                </button>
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
                setDroneImageFile(null);
                setDronePreviewUrl(null);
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
