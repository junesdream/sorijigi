import { ACCESS_CODE_HEADER, api } from "@/lib/api";
import { problemFromStatus, UNREACHABLE, type ApiProblem } from "@/lib/api-problem";

export type AccessCheck = { ok: true } | { ok: false; problem: ApiProblem };

// GET /auth/check with the typed code: the gate learns at once whether it is right, instead of
// the first real request failing later. The code is only stored after this says ok. A 401 comes
// back as `accessCodeRejected` (the gate has its own sentence for it).
export async function checkAccessCode(code: string): Promise<AccessCheck> {
  try {
    const { response } = await api.GET("/auth/check", {
      headers: { [ACCESS_CODE_HEADER]: code },
    });
    if (response.ok) return { ok: true };
    return { ok: false, problem: problemFromStatus(response.status) };
  } catch {
    return { ok: false, problem: UNREACHABLE };
  }
}
