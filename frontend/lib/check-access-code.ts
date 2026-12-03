import { ACCESS_CODE_HEADER, api } from "@/lib/api";
import { detailText } from "@/lib/detail-text";

export type AccessCheck = { ok: true } | { ok: false; message: string };

export const INVALID_CODE_MESSAGE = "Invalid access code. Please try again.";

// GET /auth/check with the typed code: the gate learns at once whether it is right, instead of
// the first real request failing later. The code is only stored after this says ok.
export async function checkAccessCode(code: string): Promise<AccessCheck> {
  try {
    const { response, error } = await api.GET("/auth/check", {
      headers: { [ACCESS_CODE_HEADER]: code },
    });
    if (response.ok) return { ok: true };
    if (response.status === 401) return { ok: false, message: INVALID_CODE_MESSAGE };
    const fallback = `Unexpected error (HTTP ${response.status}).`;
    return { ok: false, message: response.status === 429 ? detailText(error, fallback) : fallback };
  } catch {
    return { ok: false, message: "API unreachable. Please try again." };
  }
}
