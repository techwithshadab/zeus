import type { Metadata } from "next";
import "./globals.css";
import { UnofficialBanner } from "@/components/UnofficialBanner";

export const metadata: Metadata = {
  title: "Stoop — your neighbor who knows how Chicago works",
  description: "Unofficial, independent, free help with housing, City Hall and more in Chicago.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:p-2">
          Skip to content
        </a>
        <UnofficialBanner />
        {children}
        <footer className="mx-auto max-w-4xl px-4 py-10 text-xs text-stone-600">
          Stoop · Unofficial, independent, free. Data from the Chicago Data Portal and Cook County
          open data, used under their terms. Not legal, financial or insurance advice.
        </footer>
      </body>
    </html>
  );
}
