import type { Metadata } from "next";
import { Inter, Outfit } from "next/font/google";
import "./globals.css";
import Providers from "./providers";
import { OfflineProvider } from "@/components/OfflineProvider";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const outfit = Outfit({
  variable: "--font-outfit",
  subsets: ["latin"],
});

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
      className={`${inter.variable} ${outfit.variable} h-full antialiased dark`}
    >
      <body className="min-h-full w-full flex flex-col bg-background text-foreground">
        <OfflineProvider />
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
