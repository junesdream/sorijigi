import { api } from "@/lib/api";
import { FIELD_NAMES, toRequest, type FormValues, type TrackInput } from "@/lib/track-form-values";

export type SubmitResult =
  | { kind: "created"; runId: string }
  | { kind: "invalid"; fieldErrors: Partial<Record<keyof FormValues, string>>; otherErrors: string[] }
  | { kind: "error"; message: string };

type ValidationItem = { loc: (string | number)[]; msg: string };

// FastAPI "loc" is ["body", "<field>", ...]: the field is the second entry. Anything else
// (e.g. a rule that spans several fields, loc ["body"]) is not tied to one input.
function mapValidation(items: ValidationItem[]) {
  const fieldErrors: Partial<Record<keyof FormValues, string>> = {};
  const otherErrors: string[] = [];
  for (const { loc, msg } of items) {
    const field = FIELD_NAMES.find((name) => loc[0] === "body" && loc[1] === name);
    if (field) fieldErrors[field] ??= msg;
    else otherErrors.push(loc.length > 1 ? `${loc.slice(1).join(".")}: ${msg}` : msg);
  }
  return { kind: "invalid", fieldErrors, otherErrors } as const;
}

export async function submitTrack(values: FormValues): Promise<SubmitResult> {
  try {
    const { data, error, response } = await api.POST("/runs", {
      // The generated type is the full TrackInput; toRequest leaves an unchosen ai_tool out
      // on purpose, so the backend (the single source of validation) reports it.
      body: toRequest(values) as TrackInput,
    });
    if (data) return { kind: "created", runId: data.run_id };
    if (response.status === 422) {
      const items = (error as unknown as { detail?: ValidationItem[] }).detail ?? [];
      return mapValidation(items);
    }
    if (response.status === 429) {
      return { kind: "error", message: (error as unknown as { detail: string }).detail };
    }
    if (response.status === 401) {
      return { kind: "error", message: "The access code was rejected." };
    }
    return { kind: "error", message: `Unexpected error (HTTP ${response.status}).` };
  } catch {
    return { kind: "error", message: "API unreachable" };
  }
}
