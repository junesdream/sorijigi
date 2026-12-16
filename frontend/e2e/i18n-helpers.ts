import fs from "node:fs";
import path from "node:path";

// The texts of the app are the single source of truth for the per-language tests: a test looks a
// text up in messages/<locale>/<namespace>.json instead of repeating it, so a reworded
// translation does not break it, and a missing one does.
export const LOCALES = ["en", "de", "ko"] as const;
export type Locale = (typeof LOCALES)[number];

const MESSAGES = path.join(__dirname, "..", "messages");

export function namespaces(): string[] {
  return fs.readdirSync(path.join(MESSAGES, "en")).map((file) => file.replace(/\.json$/, ""));
}

export function load(locale: Locale, namespace: string): Record<string, unknown> {
  return JSON.parse(fs.readFileSync(path.join(MESSAGES, locale, `${namespace}.json`), "utf8"));
}

// msg("de", "shell", "nav.home") -> "Start". The text must be plain (no {placeholders}).
export function msg(locale: Locale, namespace: string, key: string): string {
  let value: unknown = load(locale, namespace);
  for (const part of key.split(".")) value = (value as Record<string, unknown>)[part];
  if (typeof value !== "string") throw new Error(`No text ${namespace}.${key} in ${locale}`);
  return value;
}

// English has no URL prefix (localePrefix "as-needed"); German and Korean do.
export const prefix = (locale: Locale) => (locale === "en" ? "" : `/${locale}`);
export const url = (locale: Locale, route = "/") =>
  `${prefix(locale)}${route}`.replace(/(.)\/$/, "$1") || "/";

// Every text of a namespace as "a.b.c" -> string.
export function flatten(value: unknown, trail = ""): Record<string, string> {
  if (typeof value === "string") return { [trail]: value };
  const out: Record<string, string> = {};
  for (const [key, child] of Object.entries(value as Record<string, unknown>)) {
    Object.assign(out, flatten(child, trail ? `${trail}.${key}` : key));
  }
  return out;
}
