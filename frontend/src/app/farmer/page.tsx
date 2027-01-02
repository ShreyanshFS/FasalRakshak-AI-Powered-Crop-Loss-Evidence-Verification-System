"use client";

import { Suspense, useCallback, useState, useRef, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Camera, MapPin, UploadCloud, AlertCircle, CheckCircle2, WifiOff, RefreshCcw } from "lucide-react";
import Link from "next/link";
import { SignOut } from "@/components/AccountGate";
import { apiService } from "@/lib/api";
import { countPendingOfflineClaims } from "@/lib/offline/db";
import { type SubmitOutcome, useOfflineClaimSubmit } from "@/lib/offline/useOfflineClaimSubmit";

const inputClass =
  "w-full bg-input border border-border rounded-xl p-4 text-white outline-none focus:ring-2 focus:ring-primary focus:border-transparent";

/** yyyy-mm-dd in the phone's own time zone, as <input type="date"> expects. */
function localDay(date = new Date()) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

export default function FarmerPortal() {
  return <Suspense fallback={null}><FarmerForm /></Suspense>;
}

function FarmerForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // Phase 6.4 — set when arriving from a weather-triggered draft claim
  // (claims/page.tsx's DraftClaimCard links here as /farmer?draft_id=...).
  const draftId = searchParams.get("draft_id");

  const [step, setStep] = useState(1);
  const [isLocating, setIsLocating] = useState(false);
  const [isOnline, setIsOnline] = useState(true);
  const { submitClaim, isSubmitting } = useOfflineClaimSubmit();
  const [outcome, setOutcome] = useState<SubmitOutcome | null>(null);
  const [error, setError] = useState("");
  const [pendingSync, setPendingSync] = useState(0);
  // Form State
  const [cropType, setCropType] = useState("Wheat");
  const [incidentType, setIncidentType] = useState("Flood");
  const [location, setLocation] = useState<{ lat: number; lng: number } | null>(null);
  const [address, setAddress] = useState({ village: "", district: "", state: "" });
  const [damageDay, setDamageDay] = useState(() => localDay());
  const [description, setDescription] = useState("");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const checkPendingSync = useCallback(async () => {
    setPendingSync(await countPendingOfflineClaims());
  }, []);

  // Start from what the weather alert was about, not from the form's defaults.
  useEffect(() => {
    if (!draftId) return;
    apiService.getMyReports().then((reports) => {
      const draft = reports.find((r) => r.id === draftId);
      if (!draft) return;
      setCropType(draft.crop_type);
      setIncidentType(draft.incident_type);
      setDamageDay(localDay(new Date(draft.incident_time)));
      setAddress({ village: draft.village, district: draft.district, state: draft.state });
    }).catch(() => undefined); // offline: the farmer can still choose by hand
  }, [draftId]);

  const requestLocation = () => {
    setError("");
    if (!("geolocation" in navigator)) {
      setError("This browser cannot provide a GPS location.");
      return;
    }
    setIsLocating(true);
    navigator.geolocation.getCurrentPosition(
      async ({ coords: { latitude: lat, longitude: lng } }) => {
        setLocation({ lat, lng });
        setIsLocating(false);
        try {
          const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}`);
          const { address: found } = await res.json();
          // Only fill what the farmer has not already entered.
          setAddress((current) => ({
            village: current.village || found.village || found.town || found.city || "",
            district: current.district || found.state_district || found.county || "",
            state: current.state || found.state || "",
          }));
        } catch {
          // Offline or not found: the address fields stay empty for the farmer to fill in.
        }
      },
      () => {
        setError("Could not get your location. Allow GPS for this site and try again.");
        setIsLocating(false);
      },
      { enableHighAccuracy: true, timeout: 20_000 }
    );
  };

  const handleImageCapture = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setImageFile(file);
      setPreviewUrl(URL.createObjectURL(file));
    }
  };

  useEffect(() => {
    const update = () => {
      setIsOnline(navigator.onLine);
      void checkPendingSync();
    };
    const timer = window.setTimeout(update, 0);
    const interval = window.setInterval(checkPendingSync, 5000);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      clearTimeout(timer);
      clearInterval(interval);
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, [checkPendingSync]);

  const addressComplete = Object.values(address).every((value) => value.trim());

  const handleSubmit = async () => {
    if (!location || !imageFile || !addressComplete || !damageDay) return;
    setError("");
    const result = await submitClaim({
      cropType,
      incidentType,
      village: address.village.trim(),
      district: address.district.trim(),
      state: address.state.trim(),
      ...location,
      // Only the day matters for the weather check. Noon keeps it the same day in UTC.
      incidentTime: damageDay === localDay()
        ? new Date().toISOString()
        : new Date(`${damageDay}T12:00:00`).toISOString(),
      description: description.trim(),
      draftId,
      photo: imageFile,
      photoName: imageFile.name,
    });
    if (result.status === "error") {
      setError(result.message);
      return;
    }
    setOutcome(result);
    setStep(3);
    void checkPendingSync();
  };

  const submitted = outcome?.status === "submitted";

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
          <SignOut />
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
                className={`${inputClass} appearance-none`}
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
                className={`${inputClass} appearance-none`}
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

            <label className="space-y-2 text-sm font-medium text-zinc-300">
              When did the damage happen?
              <input type="date" value={damageDay} max={localDay()} required
                onChange={(e) => setDamageDay(e.target.value)}
                className={`${inputClass} mt-2 [color-scheme:dark]`} />
            </label>

            <label className="space-y-2 text-sm font-medium text-zinc-300">
              What happened? (optional)
              <textarea value={description} maxLength={1000} rows={3}
                onChange={(e) => setDescription(e.target.value)}
                className={`${inputClass} mt-2`} />
            </label>
            
            <button 
              type="button"
              disabled={!damageDay}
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
              accept="image/jpeg,image/png,image/webp"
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

              {location && (
                <div className="grid gap-3 md:grid-cols-3">
                  {(["village", "district", "state"] as const).map((field) => (
                    <label key={field} className="text-sm font-medium text-zinc-300 capitalize">
                      {field}
                      <input value={address[field]} maxLength={100} required
                        onChange={(e) => setAddress({ ...address, [field]: e.target.value })}
                        className={`${inputClass} mt-2`} />
                    </label>
                  ))}
                </div>
              )}
              {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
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
                disabled={!location || !addressComplete || !imageFile || isSubmitting}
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
            <div className={`w-24 h-24 rounded-full flex items-center justify-center mb-4 ${submitted ? 'bg-primary/20 text-primary' : 'bg-warning/20 text-warning'}`}>
              <CheckCircle2 size={48} />
            </div>
            <h2 className="text-3xl font-display font-bold text-white">
              {submitted ? "Claim Submitted!" : "Claim Queued Offline"}
            </h2>
            <p className="text-zinc-400">
              {submitted 
                ? "We are checking your photo and the weather on that day. An official will then review your claim. Follow it under My Claims."
                : "Your claim has been securely saved to your device. It will automatically upload as soon as you regain internet connection."}
            </p>
            
            <button 
              onClick={() => {
                if (draftId) router.replace("/farmer"); // that alert is confirmed now
                setStep(1);
                setOutcome(null);
                setDescription("");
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
