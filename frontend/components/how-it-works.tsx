const STEPS = [
  "Describe your track",
  "The agent checks the AI tool's license and each platform against cited policy snapshots",
  "You review and approve",
];

export function HowItWorks() {
  return (
    <section className="flex w-full flex-col gap-4 text-center">
      <p className="text-backdrop mx-auto w-fit max-w-full px-4 py-2 text-muted-foreground">
        Check whether you may release and monetize a track made with AI tools, based on the
        official policies of the tool and the platforms.
      </p>
      <ol className="grid gap-3 text-left text-sm sm:grid-cols-3">
        {STEPS.map((step, index) => (
          <li key={step} className="neon-box flex gap-3 rounded-lg border p-3">
            <span className="neon-step flex size-6 shrink-0 items-center justify-center rounded-full text-xs">
              {index + 1}
            </span>
            <span>{step}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
