import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";
import { UserBar } from "@/components/UserBar";
import { SITE_DESCRIPTION, SITE_NAME, SITE_URL } from "@/lib/site";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const viewport: Viewport = {
  themeColor: "#0b1020",
};

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: SITE_NAME,
  description: SITE_DESCRIPTION,
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    locale: "pl_PL",
    title: SITE_NAME,
    description: SITE_DESCRIPTION,
  },
  // iOS ignores most of the manifest: these make 'Add to Home Screen' open without Safari chrome.
  appleWebApp: { capable: true, title: SITE_NAME },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/apple-touch-icon.png" },
  twitter: { card: "summary_large_image", title: SITE_NAME, description: SITE_DESCRIPTION },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="pl" className={`${geistSans.variable} ${geistMono.variable}`}>
      <body>
        {/* Reads cookies (request-time data), so it streams in its own Suspense boundary. */}
        <Suspense fallback={<div style={{ minHeight: "3rem" }} />}>
          <UserBar />
        </Suspense>
        {children}
        <footer className="site-footer">
          <Link href="/terms">Regulamin</Link> · <Link href="/privacy">Polityka prywatności</Link>
        </footer>
      </body>
    </html>
  );
}
