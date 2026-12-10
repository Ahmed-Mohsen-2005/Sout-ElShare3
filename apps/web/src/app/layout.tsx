import type { Metadata } from "next";
import { Geist, Geist_Mono, IBM_Plex_Sans_Arabic } from "next/font/google";
import "./globals.css";
import { Providers } from "@/lib/run";
import { LangProvider } from "@/lib/i18n";
import { Shell } from "@/components/Shell";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist" });
const plexAr = IBM_Plex_Sans_Arabic({ subsets: ["arabic"], weight: ["400", "500", "600"], variable: "--font-plex-ar" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });

export const metadata: Metadata = {
  title: "Sout El Share3 | صوت الشارع",
  description: "Simulated Egyptian consumer panel for pricing and offer decisions",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${geist.variable} ${plexAr.variable} ${geistMono.variable} h-full`}>
      <body className="min-h-full">
        <Providers>
          <LangProvider>
            <Shell>{children}</Shell>
          </LangProvider>
        </Providers>
      </body>
    </html>
  );
}
