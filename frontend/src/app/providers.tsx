"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createContext, useContext, useState, useEffect } from "react";

const Language = createContext(false);
export function useText() {
  const hindi = useContext(Language);
  return (en: string, hi: string) => hindi ? hi : en;
}

export default function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60 * 1000,
            retry: 1,
          },
        },
      })
  );

  const [hindi, setHindi] = useState(false);
  useEffect(() => {
    const initial = window.setTimeout(() => setHindi(localStorage.getItem("language") === "hi"), 0);
    return () => clearTimeout(initial);
  }, []);
  useEffect(() => {
    document.documentElement.lang = hindi ? "hi" : "en";
  }, [hindi]);

  return (
    <Language.Provider value={hindi}>
      <div className="bg-emerald-950 text-emerald-100 text-xs text-right px-5 py-2">
        <button type="button" className="font-medium underline underline-offset-4" onClick={() => {
          localStorage.setItem("language", hindi ? "en" : "hi");
          setHindi(!hindi);
        }}>{hindi ? "English" : "हिन्दी"}</button>
      </div>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </Language.Provider>
  );
}
