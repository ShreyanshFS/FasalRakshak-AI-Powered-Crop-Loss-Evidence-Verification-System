"use client";
import { useText } from "@/app/providers";
import Link from "next/link";
import { ArrowRight, Sprout, ShieldCheck } from "lucide-react";

export default function Home() {
  const t = useText();
  return (
    <main className="flex-1 flex flex-col items-center justify-center p-6 relative overflow-hidden min-h-screen">
      {/* Background glow effects */}
      <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-primary/20 rounded-full blur-[128px] -z-10" />
      <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-blue-500/10 rounded-full blur-[128px] -z-10" />

      <div className="text-center max-w-3xl space-y-6 mb-16">
        <h1 className="text-5xl md:text-7xl font-display font-bold tracking-tight text-white">
          Fasal<span className="text-primary">Rakshak</span>
        </h1>
        <p className="text-lg md:text-xl text-zinc-400 max-w-2xl mx-auto font-sans">
          {t("Document crop loss and follow each step of the review.", "फ़सल का नुकसान दर्ज करें और जाँच की प्रगति देखें।")}
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-6 w-full max-w-4xl z-10">
        {/* Farmer Portal Card */}
        <Link
          href="/farmer"
          className="group glass p-8 rounded-2xl flex flex-col gap-4 hover:border-primary/50 transition-all duration-300 hover:shadow-[0_0_40px_-10px_rgba(16,185,129,0.3)] hover:-translate-y-1 relative overflow-hidden"
        >
          <div className="absolute top-0 right-0 w-32 h-32 bg-primary/10 rounded-bl-full -z-10 transition-transform group-hover:scale-110" />
          <div className="w-14 h-14 bg-primary/20 rounded-xl flex items-center justify-center text-primary">
            <Sprout size={32} />
          </div>
          <div>
            <h2 className="text-2xl font-display font-semibold text-white mb-2">
              {t("Farmer Portal", "किसान पोर्टल")}
            </h2>
            <p className="text-zinc-400 font-sans">
              {t("Report crop damage instantly. Capture geotagged evidence, answer a few questions, and track your claim status.", "खेत की फ़ोटो और स्थान के साथ नुकसान दर्ज करें और अपना दावा देखें।")}
            </p>
          </div>
          <div className="mt-auto pt-4 flex items-center text-primary font-medium">
            {t("Open Reporter App", "नुकसान दर्ज करें")}
            <ArrowRight size={18} className="ml-2 group-hover:translate-x-1 transition-transform" />
          </div>
        </Link>

        {/* Official Dashboard Card */}
        <Link
          href="/dashboard"
          className="group glass p-8 rounded-2xl flex flex-col gap-4 hover:border-blue-500/50 transition-all duration-300 hover:shadow-[0_0_40px_-10px_rgba(59,130,246,0.3)] hover:-translate-y-1 relative overflow-hidden"
        >
          <div className="absolute top-0 right-0 w-32 h-32 bg-blue-500/10 rounded-bl-full -z-10 transition-transform group-hover:scale-110" />
          <div className="w-14 h-14 bg-blue-500/20 rounded-xl flex items-center justify-center text-blue-400">
            <ShieldCheck size={32} />
          </div>
          <div>
            <h2 className="text-2xl font-display font-semibold text-white mb-2">
              {t("Official Dashboard", "अधिकारी डैशबोर्ड")}
            </h2>
            <p className="text-zinc-400 font-sans">
              {t("Review field photos, weather observations and duplicate warnings before recording your decision.", "फ़ोटो, मौसम और दोहराई गई तस्वीरों की जाँच करके निर्णय लें।")}
            </p>
          </div>
          <div className="mt-auto pt-4 flex items-center text-blue-400 font-medium">
            {t("Open Verification Inbox", "दावे देखें")}
            <ArrowRight size={18} className="ml-2 group-hover:translate-x-1 transition-transform" />
          </div>
        </Link>
      </div>
    </main>
  );
}
