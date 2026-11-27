const STEPS = [
  "Describe your track",
  "The agent checks the AI tool's license and each platform against cited policy snapshots",
  "You review and approve",
];

export function HowItWorks() {
  return (
    <section className="flex w-full flex-col gap-4 text-center">
      <p className="text-muted-foreground">
        Check whether you may release and monetize a track made with AI tools, based on the
        official policies of the tool and the platforms.
      </p>
      <ol className="grid gap-3 text-left text-sm sm:grid-cols-3">
        {STEPS.map((step, index) => (
          <li key={step} className="flex gap-3 rounded-lg border p-3">
            <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-medium text-primary-foreground">
              {index + 1}
            </span>
            <span>{step}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
