import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { routing } from "@/i18n/routing";

type Title =
  | "help" | "history" | "catalog" | "policies" | "report" | "check" | "login" | "signup";

// The `title` of a page in the language of its URL (generateMetadata of every page).
export async function pageMetadata(
  params: Promise<{ locale: string }>,
  title: Title,
): Promise<Metadata> {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) return {};
  const t = await getTranslations({ locale, namespace: "shell.pageTitle" });
  return { title: t(title) };
}
