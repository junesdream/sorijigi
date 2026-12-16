import type { ReactNode } from "react";

import {
  HELP_BLOCKED, HELP_FAQ, HELP_GLOSSARY, HELP_MORE, HELP_RESULTS, HELP_STEPS,
} from "@/lib/help-content";

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="neon-box flex w-full flex-col gap-4 rounded-lg p-5">
      <h3 id={id} className="text-lg font-medium">
        {title}
      </h3>
      {children}
    </section>
  );
}

// The help page: what to do in which order, how to read a result, the questions a newcomer asks
// and the words of the app. Static text (lib/help-content.ts); it needs no access code.
export function HelpScreen() {
  return (
    <div className="flex w-full flex-col gap-6">
      <h2 className="text-2xl font-medium">Help</h2>
      <Section id="help-how" title="How it works">
        <ol className="flex flex-col gap-3 text-base">
          {HELP_STEPS.map((step, index) => (
            <li key={step.title} className="flex gap-3">
              <span className="neon-step flex size-6 shrink-0 items-center justify-center rounded-full text-sm">
                {index + 1}
              </span>
              <span>
                <span className="font-medium">{step.title}.</span> {step.text}
              </span>
            </li>
          ))}
        </ol>
        <p className="text-base text-muted-foreground">{HELP_MORE}</p>
      </Section>
      <Section id="help-results" title="Reading the result">
        <dl className="grid grid-cols-1 gap-x-4 gap-y-3 text-base sm:grid-cols-[13rem_1fr]">
          {HELP_RESULTS.map((row) => (
            <div key={row.term} className="contents">
              <dt className="font-medium">{row.term}</dt>
              <dd className="text-muted-foreground">{row.meaning}</dd>
            </div>
          ))}
        </dl>
        <p className="text-base text-muted-foreground">{HELP_BLOCKED}</p>
      </Section>
      <Section id="help-faq" title="Questions">
        <div className="flex flex-col gap-2">
          {HELP_FAQ.map((item) => (
            <details key={item.question} className="rounded-lg border px-4 py-3" data-testid="faq-item">
              <summary className="cursor-pointer text-base font-medium">{item.question}</summary>
              <p className="mt-2 text-base text-muted-foreground">{item.answer}</p>
            </details>
          ))}
        </div>
      </Section>
      <Section id="help-glossary" title="Glossary">
        <dl className="grid grid-cols-1 gap-x-4 gap-y-3 text-base sm:grid-cols-[13rem_1fr]">
          {HELP_GLOSSARY.map((entry) => (
            <div key={entry.term} className="contents">
              <dt className="font-medium">{entry.term}</dt>
              <dd className="text-muted-foreground">{entry.definition}</dd>
            </div>
          ))}
        </dl>
      </Section>
    </div>
  );
}
