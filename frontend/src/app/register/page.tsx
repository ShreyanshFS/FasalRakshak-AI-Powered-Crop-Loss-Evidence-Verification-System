"use client";
import { useText } from "@/app/providers";

import { isAxiosError } from "axios";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { api, apiService } from "@/lib/api";

export default function RegisterPage() {
  return <Suspense fallback={<p>Loading...</p>}><AccountForm /></Suspense>;
}

function AccountForm() {
  const t = useText();
  const router = useRouter();
  const searchParams = useSearchParams();
  const requested = searchParams.get("redirect");
  const redirectTarget = requested === "/farmer/claims" ? requested : null;

  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      await api.post("/auth/register", {
        name,
        phone,
        password,
        language: "en",
      });

      // Auto-login right after successful registration.
      const result = await apiService.login(phone, password);
      const destination =
        result.role === "farmer" ? redirectTarget || "/farmer" : "/dashboard";
      router.replace(destination);
    } catch (err) {
      const status = isAxiosError(err) ? err.response?.status : undefined;
      if (status === 409) {
        setError(t("This phone number already exists. Please log in.", "यह फ़ोन नंबर पहले से पंजीकृत है। लॉग इन करें।"));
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
        <p className="text-sm text-zinc-400 mb-6">{t("Create an account", "खाता बनाएँ")}</p>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-sm">
            {error}
            {(error.includes("already exists") || error.includes("पंजीकृत")) && (
              <>
                {" "}
                <Link
                  href={redirectTarget ? `/login?redirect=${encodeURIComponent(redirectTarget)}` : "/login"}
                  className="underline font-medium"
                >
                  {t("Log in", "लॉग इन")}
                </Link>
              </>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <label htmlFor="account-text" className="text-sm font-medium text-zinc-300">{t("Full Name", "पूरा नाम")}</label>
            <input
              type="text" id="account-text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full bg-input border border-border rounded-xl p-4 text-white outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              placeholder={t("Enter your name", "अपना नाम डालें")}
              autoComplete="name"
            />
          </div>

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
              maxLength={72}
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full bg-input border border-border rounded-xl p-4 text-white outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              placeholder={t("At least 8 characters", "कम से कम 8 अक्षर")}
              autoComplete="new-password"
            />
          </div>

          <p className="text-sm text-zinc-400">{t("This creates a farmer account. Officials need an administrator invitation.", "यह किसान खाता है। अधिकारी अपने प्रशासक से संपर्क करें।")}</p>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full bg-primary hover:bg-emerald-400 disabled:opacity-50 disabled:cursor-not-allowed text-primary-foreground font-semibold py-4 rounded-xl transition-colors mt-2"
          >
            {isSubmitting ? t("Creating account...", "खाता बन रहा है...") : t("Register", "पंजीकरण करें")}
          </button>
        </form>

        <p className="text-sm text-zinc-400 mt-6 text-center">
          {t("Already have an account?", "पहले से खाता है?")}{" "}
          <Link
            href={redirectTarget ? `/login?redirect=${encodeURIComponent(redirectTarget)}` : "/login"}
            className="text-emerald-400 hover:text-emerald-300 font-medium"
          >
            {t("Log in", "लॉग इन")}
          </Link>
        </p>
      </div>
    </main>
  );
}
