import type { Metadata } from "next";
import { Header } from "@/components/Header";
import "./globals.css";

export const metadata: Metadata = {
  title: "Veritas Papers — Research Paper & Article Verification",
  description: "Verify whether a research paper or article comes from a genuine source, inspect every check run, and separate source status from community opinion.",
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
