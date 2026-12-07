import { clearDraft, readDraft, writeDraft } from "@/lib/session-draft";

const ID_KEY = "catalog-current";
const CSV_KEY = "catalog-csv-draft";

const ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/; // it ends up in a URL and an API path

// The catalog the person was looking at. /catalog?id=... shows it, but the "Catalog" link of the
// menu has no id: without this the upload form would come back and the CSV would have to be
// uploaded again (which makes a second catalog).
export function rememberCatalog(id: string): void {
  writeDraft(ID_KEY, id);
}

export function recallCatalog(): string | null {
  const id = readDraft(ID_KEY);
  return typeof id === "string" && ID_PATTERN.test(id) ? id : null;
}

export function forgetCatalog(): void {
  clearDraft(ID_KEY);
}

// The CSV picked but not yet sent. A catalog file is small (128 KiB at most), so its text can be
// kept, unlike an audio file.
export type CsvDraft = { name: string; text: string };

export function loadCsvDraft(): CsvDraft | null {
  const raw = readDraft(CSV_KEY);
  if (typeof raw !== "object" || raw === null) return null;
  const { name, text } = raw as Record<string, unknown>;
  return typeof name === "string" && typeof text === "string" ? { name, text } : null;
}

export function saveCsvDraft(draft: CsvDraft): void {
  writeDraft(CSV_KEY, draft);
}

export function clearCsvDraft(): void {
  clearDraft(CSV_KEY);
}

export function csvDraftToFile(draft: CsvDraft): File {
  return new File([draft.text], draft.name, { type: "text/csv" });
}
