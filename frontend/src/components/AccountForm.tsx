"use client";

import Link from "next/link";
import { useState } from "react";
import { isAxiosError } from "axios";
import { api } from "@/lib/api";
import { saveSession, type Tokens } from "@/lib/session";

export default function AccountForm({ register = false }: { register?: boolean }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const title = register ? "Create a farmer account" : "Sign in";
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const phone = String(form.get("phone")).trim();
    const password = String(form.get("password"));
    const name = String(form.get("name")).trim();
    if (!phone || !password.trim() || (register && !name)) return setError("Complete all fields.");
    if (register && new TextEncoder().encode(password).length > 72) return setError("Use a password of up to 72 UTF-8 bytes.");
    setBusy(true);
    setError("");
    try {
      const response = await api.post<{data: Tokens & {role: string}}>(
        register ? "/auth/register" : "/auth/login",
        register ? { name, phone, password, language: "en" } : { phone, password }
      );
      const result = response.data.data;
      saveSession(result);
      const next = new URLSearchParams(location.search).get("next") ?? "";
      const target = /^\/farmer(?:\/claims|\?draft_id=[0-9a-f-]{36})?$/i.test(next) ? next : "/farmer";
      location.replace(result.role === "farmer" ? target : "/dashboard");
    } catch (e) {
      const code = isAxiosError(e) ? e.response?.status : undefined;
      setError(code === 401 ? "Incorrect phone or password." : code === 409 ? "Phone already registered. Sign in instead."
        : code === 429 ? "Too many attempts. Please wait." : "Could not continue. Check your details and connection.");
      setBusy(false);
    }
  }
  const input = "block w-full mt-2 rounded-lg bg-background border border-border p-3";
  return (
    <main className="min-h-screen grid place-items-center p-5">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-border bg-card p-7 grid gap-5">
        <Link href="/" className="font-display text-primary font-bold">FasalRakshak</Link>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {register && <label>Name<input className={input} name="name" autoComplete="name" required /></label>}
        <label>Phone<input className={input} name="phone" type="tel" autoComplete="username" required /></label>
        <label>Password<input className={input} type="password" name="password" required
          autoComplete={register ? "new-password" : "current-password"} /></label>
        {error && <p role="alert" className="text-red-400">{error}</p>}
        <button disabled={busy} className="rounded-lg bg-primary font-semibold text-primary-foreground p-3">{busy ? "Please wait?" : title}</button>
        <a className="text-primary text-sm" href={register ? "/login" : "/register"}>
          {register ? "Already registered? Sign in" : "New farmer? Create an account"}
        </a>
      </form>
    </main>
  );
}
