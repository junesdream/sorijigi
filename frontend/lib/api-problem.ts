"use client";

import { useTranslations } from "next-intl";

// A failed call as DATA, not as an English sentence: the fetch and submit helpers in lib/ return
// this (`problem`), and the component turns it into text in the page's language with
// `useProblemText()`. The server's own `detail` strings are English (pydantic and HTTP messages)
// and are never shown as the only text; where one is useful (a rejected CSV row) the component
// shows it behind a translated sentence.
export type ApiProblem =
  | { code: "signedOut" } // 401: the session is missing or has ended
  | { code: "badCredentials" } // POST /auth/login: wrong email or password
  | { code: "wrongInviteCode" } // POST /auth/register: the invite code is wrong
  | { code: "emailTaken" } // POST /auth/register: an account with this email exists
  | { code: "invalidInput" } // 422 from the sign-up: the email or the password length
  | { code: "rateLimited" }
  | { code: "unreachable" }
  | { code: "unexpected"; status: number };

// The problem for an HTTP status that has no meaning of its own in the caller.
export function problemFromStatus(status: number): ApiProblem {
  if (status === 401) return { code: "signedOut" };
  if (status === 429) return { code: "rateLimited" };
  return { code: "unexpected", status };
}

export const UNREACHABLE: ApiProblem = { code: "unreachable" };

export function useProblemText(): (problem: ApiProblem) => string {
  const t = useTranslations("errors.problem");
  return (problem) =>
    problem.code === "unexpected" ? t("unexpected", { status: problem.status }) : t(problem.code);
}
