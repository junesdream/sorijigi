"use client";

import { useTranslations } from "next-intl";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { RunViewData } from "@/lib/run-steps";
import { useLabels } from "@/lib/use-labels";

export function InputSummary({ input }: { input: RunViewData["input"] }) {
  const t = useTranslations("run.inputSummary");
  const labels = useLabels();
  const tool =
    input.ai_tool === "other" && input.ai_tool_other_name
      ? input.ai_tool_other_name
      : labels.aiTool(input.ai_tool);
  const rows: [string, string][] = [
    [t("rowTitle"), input.title],
    [t("rowArtist"), input.artist],
    [
      t("rowAiTool"),
      input.ai_tool === "none"
        ? tool
        : t("toolWithPlan", { tool, plan: labels.plan(input.plan_at_generation) }),
    ],
    [t("rowPlatforms"), input.target_platforms.map((p) => labels.platform(p)).join(", ")],
  ];
  if (input.target_platforms.includes("youtube_music_cid") && input.distributor !== "none") {
    rows.push([t("rowDistributor"), labels.distributor(input.distributor)]);
  }
  return (
    <Card className="w-full">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-[7rem_1fr] gap-x-4 gap-y-2 text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-muted-foreground">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}
