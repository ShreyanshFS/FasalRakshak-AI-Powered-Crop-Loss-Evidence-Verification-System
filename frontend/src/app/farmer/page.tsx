"use client";
import { useText } from "@/app/providers";

import { Suspense, useState, useRef, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Camera, MapPin, UploadCloud, AlertCircle, CheckCircle2, WifiOff, RefreshCcw, Satellite } from "lucide-react";
import { apiService } from "@/lib/api";
import { logout, ownerId } from "@/lib/session";
import Link from "next/link";
import { countPendingOfflineClaims } from "@/lib/offline/db";
import { useOfflineClaimSubmit } from "@/lib/offline/useOfflineClaimSubmit";

export default function FarmerPortal() {
  return <Suspense fallback={<p>Loading...</p>}><ClaimForm /></Suspense>;
}

function ClaimForm() {
  const t = useText();
  const router = useRouter();
  const searchParams = useSearchParams();
  // Phase 6.4 — set when arriving from a weather-triggered draft claim
  // (claims/page.tsx's DraftClaimCard links here as /farmer?draft_id=...).
  const draftId = searchParams.get("draft_id");
  const { submitClaim, isSubmitting } = useOfflineClaimSubmit();

  const [queued, setQueued] = useState(false);
  const [incidentTime, setIncidentTime] = useState("");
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

  const galleryRef = useRef<HTMLInputElement>(null);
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
    let active = true;
    const checkAuth = async () => {
      const token =
        typeof window !== "undefined" ? window.localStorage.getItem("access_token") : null;

      if (!token || !ownerId()) {
        const redirectTarget = draftId ? `/farmer?draft_id=${draftId}` : "/farmer";
        router.replace(`/login?redirect=${encodeURIComponent(redirectTarget)}`);
        return;
      }

      if (draftId) {
        try {
          const claims = await apiService.getMyReports();
          if (!active) return;
          const draft = claims.find(c => c.id === draftId && c.status === "pending_farmer_confirmation");
          if (!draft) throw new Error("Draft unavailable");
          const date = new Date(draft.incident_time);
          setIncidentTime(new Date(date.getTime() + 330 * 60000).toISOString().slice(0, 16));
          setCropType(draft.crop_type);
          setIncidentType(draft.incident_type);
          setGeocodeData({ village: draft.village, district: draft.district, state: draft.state });
        } catch {
          if (active) {
            alert("Draft unavailable. Check your claims online. / ड्राफ़्ट नहीं मिला। अपने दावे ऑनलाइन जाँचें।");
            router.replace("/farmer/claims");
          }
          return;
        }
      }
      setAuthReady(true);
    };
    return () => {
      active = false;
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

          // Never send precise GPS to a third party or infer a village while offline.
          setGeocodeData(previous => previous ?? { village: "", district: "", state: "" });
          setIsLocating(false);
        },
        (err) => {
          console.error(err);
          alert(t("Could not get location. Please enable GPS permissions.", "स्थान नहीं मिला। जीपीएस की अनुमति दें।"));
          setIsLocating(false);
        },
        { enableHighAccuracy: true, timeout: 15000 }
      );
    } else {
      alert(t("This browser cannot get your location.", "यह ब्राउज़र स्थान नहीं बता सकता।"));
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
      alert(t("Add your photo and GPS location.", "फ़ोटो और जीपीएस स्थान जोड़ें।"));
      return;
    }

    const { village, district, state } = geocodeData;
    if (!incidentTime || Date.parse(incidentTime + "+05:30") > Date.now()) {
      alert(t("Enter the actual incident time, up to the current time.", "नुकसान का सही समय दर्ज करें। भविष्य का समय नहीं चुनें।"));
      return;
    }

    const outcome = await submitClaim({
      cropType,
      incidentType,
      village,
      district,
      state,
      lat: location.lat,
      lng: location.lng,
      incidentTime: new Date(incidentTime + "+05:30").toISOString(),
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
      alert(t(outcome.message, "दावा भेजा नहीं गया। फ़ोटो, स्थान और खाते की जानकारी जाँचें।"));
      return;
    }

    setQueued(outcome.status === "queued");
    if (outcome.status === "queued") {
      refreshPendingCount();
    }
    setStep(3);
  };

  if (!authReady) {
    return (
      <main className="min-h-screen bg-background flex items-center justify-center">
        <p className="text-zinc-400 text-sm">
          {t("Checking session...", "खाते की जाँच हो रही है...")}
        </p>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-background flex flex-col w-full md:max-w-7xl mx-auto border-x border-border shadow-2xl relative">
      <header className="flex-wrap gap-3 p-4 border-b border-border bg-card/80 backdrop-blur-md sticky top-0 z-10 flex justify-between items-center">
        <h1 className="font-display font-semibold text-lg text-primary">FasalRakshak</h1>
        <div className="flex items-center gap-4">
          {!isOnline && <WifiOff size={16} className="text-warning" />}
          {pendingSync > 0 && (
            <span className="flex items-center gap-1 text-xs text-amber-500 bg-amber-500/10 px-2 py-1 rounded-full">
              <RefreshCcw size={12} /> {pendingSync} {t("queued", "बाकी")}
            </span>
          )}
          <Link href="/farmer/claims" className="text-xs font-medium text-emerald-400 hover:text-emerald-300">{t("My Claims", "मेरे दावे")}</Link>
          <button onClick={logout} className="text-xs text-zinc-400 hover:text-white">{t("Sign out", "लॉग आउट")}</button>
        </div>
      </header>

      <div className="flex-1 p-6 flex flex-col gap-6 overflow-y-auto">
        <div className="flex items-center gap-2 mb-4">
          <div className="flex-1 h-2 bg-primary rounded-full" />
          <div className={`flex-1 h-2 rounded-full ${step > 1 ? "bg-primary" : "bg-zinc-800"}`} />
          <div className={`flex-1 h-2 rounded-full ${step > 2 ? "bg-primary" : "bg-zinc-800"}`} />
        </div>

        <h2 className="text-2xl font-display font-bold text-white">
          {t("Report Crop Loss", "फ़सल का नुकसान दर्ज करें")}
        </h2>

        {draftId && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-400 text-sm">
            <AlertCircle size={16} />
            {t("Confirming a weather-detected draft claim — add your photo and GPS to submit it.", "मौसम के आधार पर बने दावे की पुष्टि के लिए फ़ोटो और जीपीएस जोड़ें।")}
          </div>
        )}

        {step === 1 && (
          <div className="space-y-6 flex-1 flex flex-col animate-in fade-in slide-in-from-bottom-4">
            <label className="grid gap-2 text-sm text-zinc-300">{t("When did the damage happen? (IST)", "नुकसान कब हुआ? (भारतीय समय)")}
              <input type="datetime-local" required className="bg-input p-4 rounded-xl text-white"
                value={incidentTime} onChange={e => setIncidentTime(e.target.value)} />
            </label>
            <div className="space-y-2">
              <label htmlFor="cropType" className="text-sm font-medium text-zinc-300">{t("Select Crop", "फ़सल चुनें")}</label>
              <select
                id="cropType" value={cropType}
                onChange={(e) => setCropType(e.target.value)}
                className="w-full bg-input border border-border rounded-xl p-4 text-white appearance-none outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              >
                <option value="Wheat">{t("Wheat", "गेहूँ")}</option>
                <option value="Rice">{t("Rice / Paddy", "धान")}</option>
                <option value="Cotton">{t("Cotton", "कपास")}</option>
              </select>
            </div>

            <div className="space-y-2">
              <label htmlFor="incidentType" className="text-sm font-medium text-zinc-300">{t("Incident Type", "नुकसान का कारण")}</label>
              <select
                id="incidentType" value={incidentType}
                onChange={(e) => setIncidentType(e.target.value)}
                className="w-full bg-input border border-border rounded-xl p-4 text-white appearance-none outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              >
                <option value="Flood">{t("Flood", "बाढ़")}</option>
                <option value="Drought">{t("Drought", "सूखा")}</option>
                <option value="Pest Outbreak">{t("Pest Outbreak", "कीट प्रकोप")}</option>
                <option value="Hail">{t("Hail", "ओलावृष्टि")}</option>
                <option value="Fire">{t("Fire", "आग")}</option>
                <option value="Frost">{t("Frost", "पाला")}</option>
                <option value="Cyclone">{t("Cyclone", "चक्रवात")}</option>
                <option value="Landslide">{t("Landslide", "भूस्खलन")}</option>
              </select>
            </div>

            <button
              type="button"
              disabled={!incidentTime} onClick={() => setStep(2)}
              className="mt-auto w-full bg-primary hover:bg-emerald-400 text-primary-foreground font-semibold py-4 rounded-xl transition-colors"
            >
              {t("Next Step", "आगे बढ़ें")}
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

            <input type="file" className="hidden" ref={galleryRef} accept="image/jpeg,image/png,image/webp" onChange={handleImageCapture} />
            {!previewUrl ? (
              <button type="button"
                onClick={() => fileInputRef.current?.click()}
                className="glass w-full p-6 rounded-xl flex flex-col items-center justify-center text-center gap-4 h-64 border-dashed border-2 border-zinc-700 hover:border-primary/50 transition-colors cursor-pointer"
              >
                <div className="w-16 h-16 rounded-full bg-primary/20 flex items-center justify-center text-primary">
                  <Camera size={32} />
                </div>
                <div>
                  <p className="text-white font-medium">{t("Capture Evidence", "फ़ोटो लें")}</p>
                  <p className="text-sm text-zinc-400 mt-1">{t("Take a clear, well-lit photo of the damaged crop area.", "अच्छी रोशनी में क्षतिग्रस्त फ़सल की साफ़ फ़ोटो लें।")}</p>
                </div>
              </button>
            ) : (
              <button type="button" className="relative w-full h-64 rounded-xl overflow-hidden border border-border group cursor-pointer" onClick={() => fileInputRef.current?.click()}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={previewUrl} alt="Evidence" className="w-full h-full object-cover" />
                <div className="absolute inset-0 bg-black/50 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                  <p className="text-white font-medium flex items-center gap-2"><Camera size={18}/> {t("Retake Photo", "दोबारा फ़ोटो लें")}</p>
                </div>
              </button>
            )}
            <button type="button" onClick={() => galleryRef.current?.click()} className="w-full text-sm text-emerald-300 underline underline-offset-4">
              {t("Choose a saved photo if the camera is unavailable", "कैमरा उपलब्ध नहीं है तो गैलरी से फ़ोटो चुनें")}
            </button>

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
                {t("Add RGB drone photo (optional)", "ड्रोन फ़ोटो जोड़ें (वैकल्पिक)")}
              </button>
            ) : (
              <div className="relative h-40 rounded-xl overflow-hidden border border-border group">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={dronePreviewUrl} alt="Drone evidence" className="w-full h-full object-cover" />
                <div className="absolute top-2 left-2 flex items-center gap-1 text-xs bg-black/60 text-white px-2 py-1 rounded-full">
                  <Satellite size={12} /> {t("Drone photo attached", "ड्रोन फ़ोटो जुड़ गई")}
                </div>
                <button
                  type="button"
                  onClick={clearDroneImage}
                  className="absolute top-2 right-2 text-xs bg-black/60 hover:bg-black/80 text-white px-2 py-1 rounded-full transition-colors"
                >
                  {t("Remove", "हटाएँ")}
                </button>
              </div>
            )}

            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 rounded-xl bg-zinc-900 border border-border">
                <div className="flex items-center gap-3">
                  <MapPin className={location ? "text-primary" : "text-zinc-500"} />
                  <div>
                    <p className="text-sm font-medium text-white">{t("GPS Location", "जीपीएस स्थान")}</p>
                    <p className="text-xs text-zinc-400">
                      {location ? `${location.lat.toFixed(5)}, ${location.lng.toFixed(5)}` : t("Required for verification", "सत्यापन के लिए आवश्यक")}
                    </p>
                  </div>
                </div>
                {!location && (
                  <button
                    onClick={requestLocation}
                    disabled={isLocating}
                    className="text-xs bg-zinc-800 hover:bg-zinc-700 text-white px-3 py-2 rounded-lg transition-colors"
                  >
                    {isLocating ? t("Locating...", "स्थान खोज रहे हैं...") : t("Get GPS", "स्थान प्राप्त करें")}
                  </button>
                )}
                {location && <CheckCircle2 className="text-primary" size={20} />}
              </div>
            </div>

            {geocodeData && (["village", "district", "state"] as const).map(field => (
              <label key={field} className="grid gap-1 capitalize text-sm">{t(field, {village: "गाँव", district: "ज़िला", state: "राज्य"}[field])}
                <input required maxLength={100} value={geocodeData[field]} autoComplete="off"
                  className="bg-input text-white p-3 rounded-xl"
                  readOnly={!!draftId} onChange={event => setGeocodeData({ ...geocodeData, [field]: event.target.value })} />
              </label>
            ))}
            <div className="flex gap-4 mt-auto">
              <button
                onClick={() => setStep(1)}
                className="w-1/3 bg-zinc-800 hover:bg-zinc-700 text-white font-semibold py-4 rounded-xl transition-colors"
              >
                {t("Back", "पीछे जाएँ")}
              </button>
              <button
                onClick={handleSubmit}
                disabled={!location || !geocodeData || Object.values(geocodeData).some(v => !v.trim()) || !imageFile || isSubmitting}
                className="w-2/3 bg-primary hover:bg-emerald-400 disabled:opacity-50 disabled:cursor-not-allowed text-primary-foreground font-semibold py-4 rounded-xl transition-colors flex items-center justify-center gap-2"
              >
                {isSubmitting ? t("Submitting...", "भेज रहे हैं...") : isOnline ? t("Submit Claim", "दावा भेजें") : t("Queue Offline", "ऑफ़लाइन सहेजें")}
                <UploadCloud size={18} />
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-6 flex-1 flex flex-col items-center justify-center text-center animate-in zoom-in-95">
            <div className={`w-24 h-24 rounded-full flex items-center justify-center mb-4 ${!queued ? 'bg-primary/20 text-primary' : 'bg-warning/20 text-warning'}`}>
              <CheckCircle2 size={48} />
            </div>
            <h2 className="text-3xl font-display font-bold text-white">
              {!queued ? t("Claim Submitted!", "दावा भेज दिया गया") : t("Claim Queued Offline", "दावा ऑफ़लाइन सहेजा गया")}
            </h2>
            <p className="text-zinc-400">
              {!queued
                ? t("Your evidence was received. An official will review your claim.", "आपके प्रमाण मिल गए हैं। अधिकारी आपके दावे की जाँच करेंगे।")
                : t("Saved on this device. Reopen the app online with this account to complete the upload.", "इस डिवाइस पर सहेजा गया। इंटरनेट आने पर इसी खाते से ऐप फिर खोलें।")}
            </p>

            <button
              onClick={() => {
                if (draftId) router.replace("/farmer");
                setStep(1);
                setLocation(null);
                setGeocodeData(null);
                setIncidentTime("");
                setImageFile(null);
                setPreviewUrl(null);
                setDroneImageFile(null);
                setDronePreviewUrl(null);
              }}
              className="mt-8 w-full bg-zinc-800 hover:bg-zinc-700 text-white font-semibold py-4 rounded-xl transition-colors"
            >
              {t("Report Another Claim", "दूसरा दावा दर्ज करें")}
            </button>
          </div>
        )}
      </div>
    </main>
  );
}
