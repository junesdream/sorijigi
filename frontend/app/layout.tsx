import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";

import { MatrixRain } from "@/components/matrix-rain";
import { SiteFooter } from "@/components/site-footer";
import { APP_FULL_NAME, APP_SUBTITLE } from "@/lib/brand";
import { dokdo, orbitron } from "@/lib/synthwave-font";
import "./globals.css";
import "./theme.css";
import "./synthwave.css";

const geistSans = Geist({
  variable: "--font-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: `${APP_FULL_NAME} · ${APP_SUBTITLE}`, template: `%s · ${APP_FULL_NAME}` },
  description:
    "Check music usage scenarios against curated policy documents. Informational only.",
};

// The theme is dark only (app/theme.css): <html> always has class `dark`.
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`dark ${geistSans.variable} ${geistMono.variable} ${orbitron.variable} ${dokdo.variable} antialiased`}
    >
      <body>
        <MatrixRain />
        <div className="relative z-10 flex min-h-screen flex-col">
          {children}
          <SiteFooter />
        </div>
      </body>
    </html>
  );
}
