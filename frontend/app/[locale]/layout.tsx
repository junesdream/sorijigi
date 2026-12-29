import type { Metadata } from "next";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import { notFound } from "next/navigation";
import { Geist, Geist_Mono } from "next/font/google";

import { TopBar } from "@/components/header/top-bar";
import { MatrixRain } from "@/components/matrix-rain";
import { SiteFooter } from "@/components/site-footer";
import { routing } from "@/i18n/routing";
import { APP_FULL_NAME } from "@/lib/brand";
import { notoSansKr } from "@/lib/hangul-font";
import { dokdo, orbitron } from "@/lib/synthwave-font";
import "../globals.css";
import "../theme.css";
import "../synthwave.css";

const geistSans = Geist({
  variable: "--font-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Every language is built ahead of time: /, /de, /ko (and the pages below them).
export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: LayoutProps<"/[locale]">): Promise<Metadata> {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) return {};
  const t = await getTranslations({ locale, namespace: "shell" });
  return {
    title: { default: `${APP_FULL_NAME} – ${t("tabTitle")}`, template: `%s · ${APP_FULL_NAME}` },
    description: t("metaDescription"),
  };
}

// The theme is dark only (app/theme.css): <html> always has class `dark`. `lang` is the page's
// language (screen readers, hyphenation, and the Hangul font of app/globals.css).
export default async function RootLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  // Explicit locale and messages: nothing here reads the request, so every page stays static.
  const messages = await getMessages({ locale });
  return (
    <html
      lang={locale}
      className={`dark ${geistSans.variable} ${geistMono.variable} ${orbitron.variable} ${dokdo.variable} ${notoSansKr.variable} antialiased`}
    >
      <body>
        <NextIntlClientProvider locale={locale} messages={messages}>
          <MatrixRain />
          <div className="relative z-10 flex min-h-screen flex-col">
            {/* Language and account, across the window above every page. */}
            <TopBar />
            {children}
            <SiteFooter />
          </div>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
