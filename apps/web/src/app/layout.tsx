import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, IBM_Plex_Sans_Arabic } from "next/font/google";
import "./globals.css";
import { Providers } from "@/lib/run";
import { LangProvider } from "@/lib/i18n";
import { Shell } from "@/components/Shell";

const plex = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex" });
const plexAr = IBM_Plex_Sans_Arabic({ subsets: ["arabic"], weight: ["400", "500", "600"], variable: "--font-plex-ar" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono" });

export const metadata: Metadata = {
  title: "Sout El Share3 | صوت الشارع",
  description: "Simulated Egyptian consumer panel for pricing and offer decisions",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${plex.variable} ${plexAr.variable} ${plexMono.variable} h-full`}>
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
