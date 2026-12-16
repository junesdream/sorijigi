import type { Locale } from "./routing";

// One JSON file per area and language: messages/<locale>/<namespace>.json. English is the source
// of truth and types the keys (a missing or misspelled key is a type error); German and Korean
// must have exactly the same keys and placeholders (e2e/i18n-messages.spec.ts checks it).
import accessGate from "../messages/en/gate.json";
import audio from "../messages/en/audio.json";
import catalog from "../messages/en/catalog.json";
import check from "../messages/en/check.json";
import common from "../messages/en/common.json";
import errors from "../messages/en/errors.json";
import help from "../messages/en/help.json";
import history from "../messages/en/history.json";
import home from "../messages/en/home.json";
import labels from "../messages/en/labels.json";
import policies from "../messages/en/policies.json";
import report from "../messages/en/report.json";
import review from "../messages/en/review.json";
import run from "../messages/en/run.json";
import shell from "../messages/en/shell.json";
import trackForm from "../messages/en/trackForm.json";
import uploadPack from "../messages/en/uploadPack.json";

export const EN_MESSAGES = {
  common, shell, labels, errors, gate: accessGate, home, trackForm, audio, catalog, run, report,
  review, uploadPack, history, policies, help, check,
};

export type Messages = typeof EN_MESSAGES;
export const NAMESPACES = Object.keys(EN_MESSAGES) as (keyof Messages)[];

export async function loadMessages(locale: Locale): Promise<Messages> {
  const entries = await Promise.all(
    NAMESPACES.map(async (name) => [name, (await import(`../messages/${locale}/${name}.json`)).default]),
  );
  return Object.fromEntries(entries) as Messages;
}
