"use client";

import { useState } from "react";
import Link from "next/link";
import { isAxiosError } from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { SignOut } from "@/components/AccountGate";
import { apiService, type ExportBatch, hasCertificate, saveFile } from "@/lib/api";
import { identity } from "@/lib/session";

const card = "rounded-2xl border border-border bg-card p-6 grid gap-4 content-start";
const input = "block w-full mt-2 rounded-lg bg-background border border-border p-3 [color-scheme:dark]";
const button = "rounded-lg bg-primary font-semibold text-primary-foreground p-3 disabled:opacity-50";

export default function AdminPage() {
  const [isAdmin] = useState(() => identity()?.role === "admin");
  return (
    <main className="min-h-screen max-w-5xl mx-auto p-6 grid gap-6 content-start">
      <header className="flex items-center justify-between">
        <Link href="/dashboard" className="flex items-center gap-2 text-sm text-zinc-400 hover:text-white">
          <ArrowLeft size={18} /> Dashboard
        </Link>
        <SignOut />
      </header>
      <h1 className="text-2xl font-display font-semibold text-white">Admin</h1>
      {isAdmin ? (
        <div className="grid gap-6 md:grid-cols-2"><ExportCard /><OfficialCard /></div>
      ) : (
        <p className="text-zinc-400">Only an admin account can use this page.</p>
      )}
    </main>
  );
}

/** Quotes a CSV cell, and stops spreadsheets running farmer-entered text as a formula. */
function cell(value: unknown) {
  const text = String(value ?? "");
  const safe = typeof value === "string" && /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replaceAll('"', '""')}"`;
}

function saveCsv(batch: ExportBatch) {
  const rows = batch.claims.map(({ pradhan_contact, ...claim }) => ({
    ...claim,
    pradhan_name: pradhan_contact?.name,
    pradhan_phone: pradhan_contact?.phone,
  }));
  const lines = [Object.keys(rows[0]), ...rows.map((row) => Object.values(row))];
  const csv = "\uFEFF" + lines.map((line) => line.map(cell).join(",")).join("\r\n");
  saveFile(new Blob([csv], { type: "text/csv" }), `pmfby-batch-${batch.batch_id.slice(0, 8)}.csv`);
}

function ExportCard() {
  const queryClient = useQueryClient();
  const { data: reports } = useQuery({ queryKey: ["reports"], queryFn: apiService.getReports });
  const places = [...new Set(
    (reports ?? []).filter((r) => hasCertificate(r.status)).map((r) => JSON.stringify([r.state, r.district]))
  )].sort();

  const create = useMutation({
    mutationFn: (form: FormData) => {
      const [state, district] = JSON.parse(String(form.get("place")));
      return apiService.exportBatch(state, district, String(form.get("start")), String(form.get("end")));
    },
    onSuccess: (batch) => {
      if (batch.claim_count > 0) saveCsv(batch);
      void queryClient.invalidateQueries({ queryKey: ["reports"] });
    },
  });

  return (
    <form className={card} onSubmit={(e) => { e.preventDefault(); create.mutate(new FormData(e.currentTarget)); }}>
      <h2 className="text-lg font-semibold text-white">PMFBY export</h2>
      <p className="text-sm text-zinc-400">
        Downloads approved claims as a CSV file. Each claim is exported only once, so keep the file.
      </p>
      {places.length === 0 && <p className="text-sm text-amber-400">There are no approved claims yet.</p>}
      <label>District
        <select name="place" required className={input}>
          {places.map((place) => {
            const [state, district] = JSON.parse(place);
            return <option key={place} value={place}>{district}, {state}</option>;
          })}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-4">
        <label>Damage from<input name="start" type="date" required className={input} /></label>
        <label>to<input name="end" type="date" required className={input} /></label>
      </div>
      {create.isError && <p role="alert" className="text-sm text-red-400">Export failed. Check that the dates are in order and try again.</p>}
      {create.data && (create.data.claim_count > 0 ? (
        <p className="text-sm text-emerald-400">
          Exported {create.data.claim_count} claim(s).{" "}
          <button type="button" className="underline" onClick={() => saveCsv(create.data)}>Download again</button>
        </p>
      ) : (
        <p className="text-sm text-amber-400">No new approved claims for that district and period.</p>
      ))}
      <button className={button} disabled={create.isPending || places.length === 0}>
        {create.isPending ? "Exporting…" : "Export claims"}
      </button>
    </form>
  );
}

function OfficialCard() {
  const create = useMutation({ mutationFn: apiService.createOfficial });
  return (
    <form className={card} onSubmit={(e) => {
      e.preventDefault();
      const element = e.currentTarget;
      const form = new FormData(element);
      create.mutate(
        { name: String(form.get("name")).trim(), phone: String(form.get("phone")).trim(), password: String(form.get("password")) },
        { onSuccess: () => element.reset() },
      );
    }}>
      <h2 className="text-lg font-semibold text-white">Add an official</h2>
      <p className="text-sm text-zinc-400">Officials review claims. They sign in with this phone number and password.</p>
      <label>Name<input name="name" required className={input} /></label>
      <label>Phone<input name="phone" type="tel" maxLength={20} required autoComplete="off" className={input} /></label>
      <label>Password<input name="password" type="password" minLength={8} maxLength={72} required autoComplete="new-password" className={input} /></label>
      {create.isError && (
        <p role="alert" className="text-sm text-red-400">
          {isAxiosError(create.error) && create.error.response?.status === 409
            ? "That phone number already has an account."
            : "Could not create the account. Try again."}
        </p>
      )}
      {create.isSuccess && <p className="text-sm text-emerald-400">Account created.</p>}
      <button className={button} disabled={create.isPending}>{create.isPending ? "Creating…" : "Create account"}</button>
    </form>
  );
}
