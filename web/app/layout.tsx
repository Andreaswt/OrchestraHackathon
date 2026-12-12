import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Suspense } from "react";
import { Sidebar } from "@/components/sidebar";
import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "ReelLab",
  applicationName: "ReelLab",
  description: "A small team of assistants that makes, tests and renders reels for your brand.",
  icons: { apple: { url: "/reellab-mark.png", sizes: "180x180" } },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} antialiased`}>
      <body className="font-sans">
        <div className="md:flex md:h-dvh">
          <Suspense fallback={<aside className="hidden h-dvh w-60 shrink-0 border-r border-line bg-side md:block" />}>
            <Sidebar />
          </Suspense>
          <main className="h-[calc(100dvh-3.5rem)] min-w-0 flex-1 md:h-dvh">{children}</main>
        </div>
      </body>
    </html>
  );
}
