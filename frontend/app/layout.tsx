import type { Metadata } from "next";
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
        <footer style={{ padding: "1.5rem 1rem", fontSize: "0.9rem" }}>
          <Link href="/terms">Regulamin</Link> · <Link href="/privacy">Polityka prywatności</Link>
        </footer>
      </body>
    </html>
  );
}
