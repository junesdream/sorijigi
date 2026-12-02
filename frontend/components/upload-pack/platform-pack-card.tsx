import { CopyButton } from "@/components/upload-pack/copy-button";
import { VerdictBadge } from "@/components/verdict-badge";
import type { components } from "@/lib/api-types";
import { checkLabel, PLATFORM_LABELS } from "@/lib/labels";

type PlatformPack = components["schemas"]["PlatformPack"];
type PackSource = components["schemas"]["PackSource"];

// Every item shows the finding it rests on (the code checked that the quote is in the report).
function Source({ source }: { source: PackSource }) {
  return (
    <p className="text-xs text-muted-foreground">
      Based on the {checkLabel(source.check)} finding: “{source.quote}”
    </p>
  );
}

// One platform of the upload pack. All text is plain text (the model wrote it): never markup.
export function PlatformPackCard({ pack }: { pack: PlatformPack }) {
  const checklist = pack.checklist ?? [];
  const sources = pack.disclosure_sources ?? [];
  const checklistText = checklist.map((item) => `- [ ] ${item.text}`).join("\n");
  return (
    <section
      className="flex flex-col gap-4 rounded-lg border p-4"
      aria-label={PLATFORM_LABELS[pack.platform]}
      data-testid={`pack-${pack.platform}`}
    >
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="flex-1 text-base font-medium">{PLATFORM_LABELS[pack.platform]}</h3>
        <VerdictBadge verdict={pack.verdict} />
      </div>
      {pack.ai_disclosure && (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <h4 className="flex-1 text-sm font-medium">AI disclosure</h4>
            <CopyButton text={pack.ai_disclosure} label="Copy disclosure" />
          </div>
          <p className="rounded-md bg-muted p-3 text-sm whitespace-pre-wrap">{pack.ai_disclosure}</p>
          {sources.map((source) => (
            <Source key={`${source.check}:${source.quote}`} source={source} />
          ))}
        </div>
      )}
      {checklist.length > 0 && (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <h4 className="flex-1 text-sm font-medium">Upload checklist</h4>
            <CopyButton text={checklistText} label="Copy checklist" />
          </div>
          <ol className="flex list-decimal flex-col gap-3 pl-5 text-sm">
            {checklist.map((item) => (
              <li key={`${item.source.check}:${item.text}`} className="flex flex-col gap-1">
                <span>{item.text}</span>
                <Source source={item.source} />
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
