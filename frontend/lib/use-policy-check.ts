"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useProblemText } from "@/lib/api-problem";
import {
  fetchCheck,
  fetchLatestCheck,
  startCheck,
  submitPolicyReview,
  type PolicyCheckData,
  type PolicyProblem,
} from "@/lib/fetch-policy-check";

const POLL_MS = 2000;

// The text of a failed call in the language of the page. The server's own sentence (English) is
// shown only behind a translated one.
export function usePolicyProblemText(): (problem: PolicyProblem) => string {
  const t = useTranslations("policies.problem");
  const generic = useProblemText();
  return (problem) => {
    switch (problem.code) {
      case "noCheckLoaded":
        return t("noCheckLoaded");
      case "rateLimit":
      case "reviewRefused":
        return problem.detail
          ? t(`${problem.code}Detail`, { detail: problem.detail })
          : t(problem.code);
      default:
        return generic(problem);
    }
  };
}

// State of the /policies page: the latest check (GET /policy-checks/latest) and a poll of it
// while its status is `running` (a check takes a few seconds up to about a minute). Leaving the
// page stops the poll; the check itself keeps running on the server.
export function usePolicyCheck() {
  const [check, setCheck] = useState<PolicyCheckData | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<PolicyProblem | null>(null);
  const [starting, setStarting] = useState(false);
  const [polls, setPolls] = useState(0); // counts poll answers: each one schedules the next
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    void fetchLatestCheck().then((result) => {
      if (!alive.current) return;
      setLoaded(true);
      if ("problem" in result) setError(result.problem);
      else setCheck(result.check);
    });
    return () => {
      alive.current = false;
    };
  }, []);

  const checkId = check?.check_id;
  const running = check?.status === "running";
  useEffect(() => {
    if (!checkId || !running) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      void fetchCheck(checkId).then((result) => {
        if (cancelled) return;
        if ("problem" in result) setError(result.problem);
        else {
          setError(null);
          setCheck(result.check);
        }
        setPolls((n) => n + 1);
      });
    }, POLL_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [checkId, running, polls]);

  const run = useCallback(async () => {
    setStarting(true);
    setError(null);
    const started = await startCheck();
    if (started.kind === "error") {
      setError(started.problem);
      setStarting(false);
      return;
    }
    // The new check (or the one that is already running) is the latest one.
    const latest = await fetchLatestCheck();
    if (!alive.current) return;
    if ("problem" in latest) setError(latest.problem);
    else setCheck(latest.check);
    setStarting(false);
  }, []);

  // Returns the problem, or null when the decision was stored.
  const review = useCallback(
    async (
      file: string, decision: "accept" | "dismiss", note: string,
    ): Promise<PolicyProblem | null> => {
      if (!checkId) return { code: "noCheckLoaded" };
      const result = await submitPolicyReview(checkId, file, decision, note);
      if ("problem" in result) return result.problem;
      if (alive.current) setCheck(result.check);
      return null;
    },
    [checkId],
  );

  return { check, loaded, error, starting, run, review };
}
