import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { ThemeProvider } from "@/components/theme-provider";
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
  title: { default: "AI Music Rights & Compliance Agent", template: "%s · AI Music Rights" },
  description:
    "Check music usage scenarios against curated policy documents. Informational only.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} antialiased`}
    >
      <body className="flex min-h-screen flex-col">
        <ThemeProvider>
          {children}
          <footer className="border-t px-4 py-4 text-center text-sm text-muted-foreground">
            Not legal advice. Findings are based on policy snapshots and must be reviewed by a
            human.
          </footer>
        </ThemeProvider>
      </body>
    </html>
  );
}
