"use client";

import { useTranslations } from "next-intl";

import type { components } from "@/lib/api-types";
import { problemFromStatus, useProblemText, type ApiProblem } from "@/lib/api-problem";

type AudioCode = components["schemas"]["AudioError"]["code"];
type ErrorBody = { detail?: string; code?: AudioCode | string } | undefined;

// A failed audio call as DATA (see lib/api-problem.ts): the component turns it into text in the
// page's language with `useAudioProblemText()`. `detail` is the server's own English sentence.
export type AudioProblem =
  | { code: "tooLarge" | "unsupportedFormat" | "unreadable" | "runFinished" }
  | { code: "alreadyAnalysed" | "unavailable" | "disabled" | "runNotFound" }
  | { code: "lengthRange"; detail: string }
  | { code: "busy"; seconds: number }
  | { code: "tooManyUploads"; detail: string }
  | ApiProblem;

// What a person should read for each answer of POST /runs/{id}/audio. Messages with limits that
// are server settings (too short / too long) carry the server's own sentence as `detail`.
export function audioProblem(
  status: number, body: ErrorBody, retryAfter: string | null,
): AudioProblem {
  const code = body?.code ?? body?.detail;
  const detail = typeof body?.detail === "string" ? body.detail : "";
  switch (code) {
    case "too_large":
      return { code: "tooLarge" };
    case "unsupported_format":
      return { code: "unsupportedFormat" };
    case "too_short":
    case "too_long":
      return { code: "lengthRange", detail };
    case "unreadable":
      return { code: "unreadable" };
    case "run_finished":
      return { code: "runFinished" };
    case "audio_already_analysed":
      return { code: "alreadyAnalysed" };
    case "audio_busy":
      return { code: "busy", seconds: Number(retryAfter) };
    case "audio_unavailable":
      return { code: "unavailable" };
    case "audio_disabled":
      return { code: "disabled" };
  }
  if (status === 429) return { code: "tooManyUploads", detail };
  if (status === 404) return { code: "runNotFound" };
  return problemFromStatus(status);
}

export function useAudioProblemText(): (problem: AudioProblem) => string {
  const t = useTranslations("audio.problem");
  const problemText = useProblemText();
  return (problem) => {
    switch (problem.code) {
      case "lengthRange":
        return problem.detail ? t("lengthRangeDetail", { detail: problem.detail }) : t("lengthRange");
      case "tooManyUploads":
        return problem.detail
          ? t("tooManyUploadsDetail", { detail: problem.detail })
          : t("tooManyUploads");
      case "busy":
        return problem.seconds > 0 ? t("busyIn", { seconds: problem.seconds }) : t("busy");
      case "signedOut":
      case "badCredentials":
      case "wrongInviteCode":
      case "emailTaken":
      case "invalidInput":
      case "rateLimited":
      case "unreachable":
      case "unexpected":
        return problemText(problem);
      default:
        return t(problem.code);
    }
  };
}
