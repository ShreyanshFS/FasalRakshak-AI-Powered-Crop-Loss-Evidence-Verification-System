"use client";
import { useText } from "@/app/providers";

import { isAxiosError } from "axios";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { apiService } from "@/lib/api";

export default function LoginPage() {
  return <Suspense fallback={<p>Loading...</p>}><AccountForm /></Suspense>;
}

function AccountForm() {
  const t = useText();
  const router = useRouter();
  const searchParams = useSearchParams();
  const requested = searchParams.get("redirect");
  const redirectTarget = requested === "/farmer/claims" ||
    /^\/farmer\?draft_id=[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(requested ?? "")
    ? requested : null;

  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      const result = await apiService.login(phone, password);
      const destination =
        result.role === "farmer" ? redirectTarget || "/farmer" : "/dashboard";
      router.replace(destination);
    } catch (err) {
      const status = isAxiosError(err) ? err.response?.status : undefined;
      if (status === 401) {
        setError(t("Incorrect phone number or password.", "फ़ोन नंबर या पासवर्ड गलत है।"));
      } else if (status === 422) {
        setError(t("Check your phone number and password length.", "फ़ोन नंबर और पासवर्ड की लंबाई जाँचें।"));
      } else if (status === 429) {
        setError(t("Too many attempts. Try again later.", "बहुत ज़्यादा प्रयास हुए। बाद में फिर कोशिश करें।"));
      } else {
        setError(t("Could not reach the server. Please try again.", "सर्वर से संपर्क नहीं हुआ। दोबारा कोशिश करें।"));
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-background flex items-center justify-center p-6">
      <div className="w-full max-w-md glass p-8 rounded-xl border border-border">
        <h1 className="font-display font-semibold text-2xl text-white mb-1">FasalRakshak</h1>
        <p className="text-sm text-zinc-400 mb-6">{t("Log in to continue", "आगे बढ़ने के लिए लॉग इन करें")}</p>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <label htmlFor="account-tel" className="text-sm font-medium text-zinc-300">{t("Phone Number", "फ़ोन नंबर")}</label>
            <input
              type="tel" id="account-tel"
              required
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full bg-input border border-border rounded-xl p-4 text-white outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              placeholder={t("Enter phone number", "फ़ोन नंबर डालें")}
              autoComplete="tel"
            />
          </div>

          <div className="space-y-2">
            <label htmlFor="account-password" className="text-sm font-medium text-zinc-300">{t("Password", "पासवर्ड")}</label>
            <input
              type="password" id="account-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full bg-input border border-border rounded-xl p-4 text-white outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              placeholder={t("Enter password", "पासवर्ड डालें")}
              autoComplete="current-password"
            />
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full bg-primary hover:bg-emerald-400 disabled:opacity-50 disabled:cursor-not-allowed text-primary-foreground font-semibold py-4 rounded-xl transition-colors mt-2"
          >
            {isSubmitting ? t("Logging in...", "लॉग इन हो रहा है...") : t("Log In", "लॉग इन")}
          </button>
        </form>

        <p className="text-sm text-zinc-400 mt-6 text-center">
          {t("Need an account?", "खाता नहीं है?")}{" "}
          <Link
            href={redirectTarget ? `/register?redirect=${encodeURIComponent(redirectTarget)}` : "/register"}
            className="text-emerald-400 hover:text-emerald-300 font-medium"
          >
            {t("Register", "पंजीकरण करें")}
          </Link>
        </p>
      </div>
    </main>
  );
}
