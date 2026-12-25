import type { Metadata } from "next";
import { Header } from "@/components/Header";
import "./globals.css";

export const metadata: Metadata = {
  title: "Veritas Desk — Evidence-Based Search & Validation",
  description: "Verify claims with multi-source retrieval, contradiction analysis, and traceable citations.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Header />
        <main className="container" style={{ paddingTop: 32, paddingBottom: 64 }}>
          {children}
        </main>
      </body>
    </html>
  );
}
