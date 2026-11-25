import type { Metadata } from "next";
import "@fontsource/geist-sans/400.css";
import "@fontsource/geist-sans/500.css";
import "@fontsource/geist-sans/600.css";
import "@fontsource/geist-mono/400.css";
import "@fontsource/geist-mono/500.css";
import "@fontsource/newsreader/400.css";
import "@fontsource/newsreader/500.css";
import "./globals.css";
import { AetherProviders } from "@/components/providers";
import { AetherShell } from "@/components/aether-shell";

export const metadata: Metadata = {
  title: "AETHER — Observatory of Knowledge",
  description: "Local-first scientific research workbench with verified provenance.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col bg-[var(--bg)] text-[var(--text)]">
        <AetherProviders>
          <AetherShell>{children}</AetherShell>
        </AetherProviders>
      </body>
    </html>
  );
}
