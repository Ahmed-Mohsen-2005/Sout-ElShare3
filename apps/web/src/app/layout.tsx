import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/lib/run";
import { LangProvider } from "@/lib/i18n";
import { Shell } from "@/components/Shell";

export const metadata: Metadata = {
  title: "Sout El Share3 | صوت الشارع",
  description: "Simulated Egyptian consumer panel for pricing and offer decisions",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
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
