import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";
import { UserBar } from "@/components/UserBar";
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
  title: "DevQuiz",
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
      </body>
    </html>
  );
}
