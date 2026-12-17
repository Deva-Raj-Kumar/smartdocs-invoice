import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { SidebarShell } from "@/components/layout/SidebarShell";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "SmartDocs Verify | Smart Invoice Extraction & Verification",
  description:
    "AI-assisted PDF invoice extraction, deterministic validation, duplicate detection, and human verification workflow.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${inter.className} antialiased`}>
        <SidebarShell>{children}</SidebarShell>
      </body>
    </html>
  );
}
