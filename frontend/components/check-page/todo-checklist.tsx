"use client";

import { useTranslations } from "next-intl";

import { SafeMarkdown } from "@/components/safe-markdown";
import { Checkbox } from "@/components/ui/checkbox";
import { useChecklist } from "@/lib/use-checklist";

function Group({
  title, items, done, onToggle, idPrefix,
}: {
  title: string;
  items: string[];
  done: Set<string>;
  onToggle: (item: string) => void;
  idPrefix: string;
}) {
  if (items.length === 0) return null;
  return (
    <div>
      <p className="text-base font-medium">{title}</p>
      <ul className="mt-2 flex flex-col gap-2">
        {items.map((item, index) => {
          const id = `${idPrefix}-${index}`;
          return (
            <li key={item}>
              <label htmlFor={id} className="flex cursor-pointer items-start gap-3 text-base">
                <Checkbox
                  id={id}
                  className="mt-0.5"
                  checked={done.has(item)}
                  onCheckedChange={() => onToggle(item)}
                />
                <span className={done.has(item) ? "text-muted-foreground line-through" : ""}>
                  <SafeMarkdown>{item}</SafeMarkdown>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// The to-dos of one check as a checklist: required actions, then the conditions for earning
// money (both exactly as the report has them). Ticks stay in this browser only.
export function TodoChecklist({
  runId, check, actions, conditions,
}: {
  runId: string;
  check: string;
  actions: string[];
  conditions: string[];
}) {
  const t = useTranslations("check.checklist");
  const { done, toggle } = useChecklist(`todo:${runId}:${check}`);
  const all = [...actions, ...conditions];
  const ticked = all.filter((item) => done.has(item)).length;
  return (
    <div className="flex flex-col gap-4" data-testid="todo-checklist">
      <div className="flex items-baseline justify-between gap-3">
        <h4 className="font-medium">{t("title")}</h4>
        {all.length > 0 && (
          <span className="text-sm text-muted-foreground" data-testid="todo-progress">
            {t("progress", { done: ticked, total: all.length })}
          </span>
        )}
      </div>
      {all.length === 0 && <p className="text-base text-muted-foreground">{t("empty")}</p>}
      <Group title={t("actions")} items={actions} done={done} onToggle={toggle} idPrefix={`${check}-a`} />
      <Group
        title={t("conditions")} items={conditions} done={done} onToggle={toggle}
        idPrefix={`${check}-c`}
      />
    </div>
  );
}
