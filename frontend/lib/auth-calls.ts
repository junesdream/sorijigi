import { api } from "@/lib/api";
import { problemFromStatus, UNREACHABLE, type ApiProblem } from "@/lib/api-problem";
import { loadSession } from "@/lib/load-session";
import { signedOutByChoice } from "@/lib/session";

export type AuthResult = { ok: true } | { ok: false; problem: ApiProblem };

// The `detail` of an error body when it is one of the API's short codes (a string).
function detailOf(error: unknown): string | null {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  return typeof detail === "string" ? detail : null;
}

// POST /auth/login (a form, as the OAuth2 password flow wants it): the answer is a cookie, which
// the browser keeps and the page never sees. 400 is "wrong email or password".
export async function logIn(email: string, password: string): Promise<AuthResult> {
  try {
    const { response } = await api.POST("/auth/login", {
      body: { username: email, password, scope: "" },
      bodySerializer: (body) => new URLSearchParams({ username: body.username, password: body.password }),
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
    if (response.status === 400) return { ok: false, problem: { code: "badCredentials" } };
    if (!response.ok) return { ok: false, problem: problemFromStatus(response.status) };
    await loadSession(true);
    return { ok: true };
  } catch {
    return { ok: false, problem: UNREACHABLE };
  }
}

// POST /auth/register with the invite code, then the login: a new account is signed in at once.
export async function signUp(
  email: string,
  password: string,
  inviteCode: string,
): Promise<AuthResult> {
  try {
    const { response, error } = await api.POST("/auth/register", {
      body: { email, password, invite_code: inviteCode },
    });
    if (response.status === 403) return { ok: false, problem: { code: "wrongInviteCode" } };
    if (response.status === 400 && detailOf(error) === "REGISTER_USER_ALREADY_EXISTS") {
      return { ok: false, problem: { code: "emailTaken" } };
    }
    if (response.status === 422) return { ok: false, problem: { code: "invalidInput" } };
    if (!response.ok) return { ok: false, problem: problemFromStatus(response.status) };
  } catch {
    return { ok: false, problem: UNREACHABLE };
  }
  return logIn(email, password);
}

// POST /auth/logout clears the cookie. Whatever the answer, this tab is signed out afterwards
// (a 401 means there was no session any more; an unreachable API cannot keep the person in).
export async function logOut(): Promise<void> {
  try {
    await api.POST("/auth/logout");
  } catch {
    // the cookie stays until it expires, the page is signed out all the same
  }
  signedOutByChoice();
}
