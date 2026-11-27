import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { AI_TOOL_LABELS, DISTRIBUTOR_LABELS, PLAN_LABELS, PLATFORM_LABELS } from "@/lib/labels";
import type { RunViewData } from "@/lib/run-steps";

export function InputSummary({ input }: { input: RunViewData["input"] }) {
  const tool =
    input.ai_tool === "other" && input.ai_tool_other_name
      ? input.ai_tool_other_name
      : AI_TOOL_LABELS[input.ai_tool];
  const rows: [string, string][] = [
    ["Title", input.title],
    ["Artist", input.artist],
    ["AI tool", input.ai_tool === "none" ? tool : `${tool} (${PLAN_LABELS[input.plan_at_generation]})`],
    ["Platforms", input.target_platforms.map((p) => PLATFORM_LABELS[p]).join(", ")],
  ];
  if (input.target_platforms.includes("youtube_music_cid") && input.distributor !== "none") {
    rows.push(["Distributor", DISTRIBUTOR_LABELS[input.distributor]]);
  }
  return (
    <Card className="w-full">
      <CardHeader>
        <CardTitle>Track</CardTitle>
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
