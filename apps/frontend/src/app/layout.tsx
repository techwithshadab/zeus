import type { Metadata, Viewport } from "next";
import { Archivo, Hanken_Grotesk } from "next/font/google";
import "./globals.css";
import { LetsChat } from "@/components/chat/LetsChat";
import { MockModeNotice } from "@/components/MockModeNotice";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { serverConfig } from "@/lib/config";

const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo", display: "swap" });
const hanken = Hanken_Grotesk({ subsets: ["latin"], variable: "--font-hanken", display: "swap" });

export const metadata: Metadata = {
  title: "Zeus · Your first Chicago home, a bolt of clarity",
  description:
    "A plain-English guide for Chicago renters and buyers: your rights, what to check, insurance costs and radon, neighborhood by neighborhood.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#F3EEE5",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const { mockMode } = serverConfig();
  return (
    <html lang="en" className={`${archivo.variable} ${hanken.variable}`}>
      <body className="min-h-screen font-sans antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-paper focus:p-2 focus:text-ink"
        >
          Skip to content
        </a>
        {/* Emergency banners are portalled here so they sit above everything else (the skip link is visually hidden). */}
        <div id="emergency-root" className="sticky top-0 z-50" />
        {mockMode && <MockModeNotice />}
        <SiteHeader />
        {children}
        <SiteFooter />
        <LetsChat />
      </body>
    </html>
  );
}
