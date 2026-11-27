import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AI Music Rights & Compliance Agent",
  description:
    "Check music usage scenarios against curated policy documents. Informational only.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} antialiased`}
    >
      <body className="flex min-h-screen flex-col">
        {children}
        <footer className="border-t px-4 py-4 text-center text-sm text-muted-foreground">
          Not legal advice. Findings are based on policy snapshots and must be reviewed by a human.
        </footer>
      </body>
    </html>
  );
}
