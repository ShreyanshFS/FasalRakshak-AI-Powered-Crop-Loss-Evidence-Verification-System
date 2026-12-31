"use client";

import { useEffect, useState } from "react";
import { identity, signOut } from "@/lib/session";

export function SignOut() {
  return <button type="button" className="text-xs text-zinc-300 hover:text-white" onClick={signOut}>Sign out</button>;
}

export function AccountGate({ farmer, children }: { farmer: boolean; children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const check = () => {
      const user = identity();
      if (!user) {
        const next = encodeURIComponent(location.pathname + location.search);
        location.replace("/login?next=" + next);
      } else if ((user.role === "farmer") !== farmer) {
        location.replace(user.role === "farmer" ? "/farmer" : "/dashboard");
      } else {
        setReady(true);
      }
    };
    check();
    window.addEventListener("pageshow", check);
    return () => window.removeEventListener("pageshow", check);
  }, [farmer]);
  return ready ? children : null;
}
