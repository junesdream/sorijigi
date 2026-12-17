import { useTranslations } from "next-intl";

import { CopyButton } from "@/components/upload-pack/copy-button";
import { VerdictBadge } from "@/components/verdict-badge";
import type { components } from "@/lib/api-types";
import { useLabels } from "@/lib/use-labels";

type PlatformPack = components["schemas"]["PlatformPack"];
type PackEntry = components["schemas"]["PackEntry"];

// Every item is an entry of the report; the text is copied from it by the backend, not written
// by the model. This line says which check and which part of it the item comes from.
function Origin({ entry, quote = false }: { entry: PackEntry; quote?: boolean }) {
  const t = useTranslations("uploadPack.card");
  const labels = useLabels();
  const values = { check: labels.check(entry.check), kind: t(`kind.${entry.kind}`) };
  return (
    <p className="text-base text-muted-foreground">
      {quote ? t("originQuote", { ...values, text: entry.text }) : t("origin", values)}
    </p>
  );
}

// One platform of the upload pack. All text is plain text: never markup.
export function PlatformPackCard({ pack }: { pack: PlatformPack }) {
  const t = useTranslations("uploadPack.card");
  const labels = useLabels();
  const checklist = pack.checklist ?? [];
  const sources = pack.disclosure_sources ?? [];
  const checklistText = checklist.map((item) => `- [ ] ${item.text}`).join("\n");
  return (
    <section
      className="neon-box flex flex-col gap-4 rounded-lg p-4"
      aria-label={labels.platform(pack.platform)}
      data-testid={`pack-${pack.platform}`}
    >
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="flex-1 text-base font-medium">{labels.platform(pack.platform)}</h3>
        <VerdictBadge verdict={pack.verdict} />
      </div>
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h4 className="flex-1 text-base font-medium">{t("aiDisclosure")}</h4>
          <CopyButton text={pack.ai_disclosure} label={t("copyDisclosure")} />
        </div>
        <p className="rounded-md bg-muted p-3 text-base whitespace-pre-wrap">{pack.ai_disclosure}</p>
        {sources.map((source) => (
          <Origin key={source.id} entry={source} quote />
        ))}
      </div>
      {checklist.length > 0 && (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <h4 className="flex-1 text-base font-medium">{t("checklist")}</h4>
            <CopyButton text={checklistText} label={t("copyChecklist")} />
          </div>
          <ol className="flex list-decimal flex-col gap-3 pl-5 text-base">
            {checklist.map((item) => (
              <li key={item.id} className="flex flex-col gap-1">
                <span>{item.text}</span>
                <Origin entry={item} />
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
