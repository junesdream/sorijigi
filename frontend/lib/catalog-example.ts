import type { components } from "@/lib/api-types";

type Column = keyof components["schemas"]["TrackInput"];

// One column per field of the single-track form (same names, same rules). A list holds its
// values separated by "|"; an empty cell means "not given".
const COLUMNS: Column[] = [
  "title",
  "artist",
  "ai_tool",
  "plan_at_generation",
  "official_download",
  "distributor",
  "ai_parts",
  "human_parts",
  "target_platforms",
  "monetize",
  "notes",
];

// The notes are prose and come in the language of the page; titles, names and the values of the
// other columns (the API's own) are the same everywhere.
export type ExampleNotes = { first: string; third: string };

const rows = (notes: ExampleNotes): Partial<Record<Column, string>>[] => [
  {
    title: "Midnight Drive",
    artist: "Nova Lane",
    ai_tool: "suno",
    plan_at_generation: "pro",
    official_download: "true",
    distributor: "none",
    ai_parts: "composition|instrumental",
    human_parts: "lyrics|vocals",
    target_platforms: "spotify|youtube_channel",
    monetize: "true",
    notes: notes.first,
  },
  {
    title: "Glass Rain",
    artist: "Nova Lane",
    ai_tool: "udio",
    plan_at_generation: "free",
    distributor: "amuse",
    ai_parts: "composition|instrumental|vocals",
    human_parts: "lyrics",
    target_platforms: "spotify|youtube_music_cid|deezer",
    monetize: "true",
  },
  {
    title: "Paper Boats",
    artist: "Nova Lane",
    ai_tool: "none",
    distributor: "none",
    human_parts: "composition|lyrics|vocals|instrumental",
    target_platforms: "soundcloud",
    monetize: "false",
    notes: notes.third,
  },
];

function cell(value: string | undefined): string {
  const text = value ?? "";
  return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function exampleCsv(notes: ExampleNotes): string {
  return (
    [COLUMNS.join(","), ...rows(notes).map((row) => COLUMNS.map((c) => cell(row[c])).join(","))]
      .join("\n") + "\n"
  );
}

export const EXAMPLE_CSV_FILENAME = "music-rights-catalog-example.csv";

// A data URL works as a download link without any script.
export function exampleCsvHref(notes: ExampleNotes): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(exampleCsv(notes))}`;
}
