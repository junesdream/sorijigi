"use client";

import { useTranslations } from "next-intl";
import { useMemo } from "react";

import type { components } from "@/lib/api-types";
import {
  AI_TOOL_VALUES, DISTRIBUTOR_VALUES, PART_VALUES, PLAN_VALUES, PLATFORM_ORDER,
  RUN_STATUS_VARIANTS, SNAPSHOT_STATUS_VARIANTS, VERDICT_VALUES,
} from "@/lib/labels";

type S = components["schemas"];
type Check = S["CheckResult"]["check"];
type Option<V extends string> = { value: V; label: string };

// The texts of every enum of the API, in the language of the page (messages/<locale>/labels.json).
// `options` are the value/label lists of the selects and checkbox groups, in the order of the API.
export function useLabels() {
  const t = useTranslations("labels");
  return useMemo(() => {
    const options = <V extends string>(values: V[], label: (v: V) => string): Option<V>[] =>
      values.map((value) => ({ value, label: label(value) }));
    const aiTool = (v: S["AiTool"]) => t(`aiTool.${v}`);
    const plan = (v: S["Plan"]) => t(`plan.${v}`);
    const distributor = (v: S["Distributor"]) => t(`distributor.${v}`);
    const part = (v: S["Part"]) => t(`part.${v}`);
    const platform = (v: S["Platform"]) => t(`platform.${v}`);
    const verdict = (v: S["Verdict"]) => t(`verdict.${v}`);
    // "rejected" is a finished run whose report the reviewer rejected.
    const runStatus = (status: S["RunStatus"], reportStatus?: S["ReportStatus"]) => {
      const key = status === "done" && reportStatus === "rejected" ? "rejected" : status;
      return { label: t(`runStatus.${key}`), variant: RUN_STATUS_VARIANTS[key] };
    };
    return {
      aiTool, plan, distributor, part, platform, verdict,
      platformShort: (v: S["Platform"]) => t(`platformShort.${v}`),
      monetization: (v: S["CheckResult"]["monetization"]) => t(`monetization.${v}`),
      reportStatus: (v: S["ReportStatus"]) => t(`reportStatus.${v}`),
      topic: (v: "ai_disclosure" | "monetization") => t(`topic.${v}`),
      // "license" is the AI tool's terms; every other check is one platform.
      check: (c: Check) => (c === "license" ? t("check.license") : platform(c)),
      checkShort: (c: Check) => (c === "license" ? t("checkShort.license") : t(`platformShort.${c}`)),
      runStatus,
      snapshotStatus: (v: S["SnapshotCheck"]["status"]) => ({
        label: t(`snapshotStatus.${v}`), variant: SNAPSHOT_STATUS_VARIANTS[v],
      }),
      options: {
        aiTool: options(AI_TOOL_VALUES, aiTool),
        plan: options(PLAN_VALUES, plan),
        distributor: options(DISTRIBUTOR_VALUES, distributor),
        part: options(PART_VALUES, part),
        platform: options([...PLATFORM_ORDER], platform),
        verdict: options(VERDICT_VALUES, verdict),
      },
    };
  }, [t]);
}

export type Labels = ReturnType<typeof useLabels>;
