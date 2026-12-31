import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "@fontsource-variable/outfit";
import "./globals.css";
import Providers from "./providers";
import { OfflineProvider } from "@/components/OfflineProvider";

export const metadata: Metadata = {
  title: "FasalRakshak | AI Crop Loss Verification",
  description: "AI-Powered Crop Loss Evidence & Verification System",
  manifest: "/manifest.json",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className="h-full antialiased dark"
    >
      <body className="min-h-full w-full flex flex-col bg-background text-foreground">
        <OfflineProvider />
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
