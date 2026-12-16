import Link from "next/link";

const STEPS = [
  "Describe your track",
  "We check the AI tool's license and each platform",
  "You read the result and decide",
  "Get your upload pack",
];

// The whole path in one row (one per line on a phone), and the way to the help page.
export function StepsRow() {
  return (
    <section className="flex w-full flex-col gap-3">
      <ol aria-label="How it works" className="flex w-full flex-col gap-2 text-left text-base sm:flex-row sm:gap-3">
        {STEPS.map((step, index) => (
          <li key={step} className="neon-box flex flex-1 items-start gap-3 rounded-lg border p-3">
            <span className="neon-step flex size-6 shrink-0 items-center justify-center rounded-full text-sm">
              {index + 1}
            </span>
            <span>{step}</span>
          </li>
        ))}
      </ol>
      <p className="text-backdrop mx-auto w-fit px-4 py-1 text-base">
        New here?{" "}
        <Link
          href="/help"
          className="rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Read the help page
        </Link>
      </p>
    </section>
  );
}
