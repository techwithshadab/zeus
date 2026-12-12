import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "./globals.css";
import { MockModeNotice } from "@/components/MockModeNotice";
import { SiteHeader } from "@/components/SiteHeader";
import { UnofficialBanner } from "@/components/UnofficialBanner";
import { serverConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: "Zeus — your neighbor who knows how Chicago works",
  description: "Unofficial, independent, free help with housing, City Hall and more in Chicago.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#f5f1ea",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const { mockMode } = serverConfig();
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:p-2 focus:text-ink"
        >
          Skip to content
        </a>
        {/* Emergency banners are portalled here so they sit above everything else (the skip link is visually hidden). */}
        <div id="emergency-root" className="sticky top-0 z-50" />
        <UnofficialBanner />
        {mockMode && <MockModeNotice />}
        <SiteHeader />
        {children}
        <footer className="mx-auto max-w-6xl px-4 py-10 text-xs text-muted">
          <p>
            Zeus · Unofficial, independent, free. Not affiliated with the City of Chicago. Data from the Chicago Data
            Portal and Cook County open data, used under their terms. Not legal, financial or insurance advice.
          </p>
          <p className="mt-2">
            <Link href="/about" className="text-lake underline">
              About Zeus, our data sources and limits
            </Link>
          </p>
        </footer>
      </body>
    </html>
  );
}
