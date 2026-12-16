import Link from "next/link";

const CARD =
  "neon-box flex flex-col gap-2 rounded-lg p-5 text-left transition-colors hover:bg-card/80 " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

// The two ways to start. "Check one track" stays on this page (the form below is the anchor
// `#new-check`, see app/page.tsx); "Check a whole album" is the catalog page. Both are links, so
// the whole card is the target.
export function ModeCards() {
  return (
    <section aria-label="Start a check" className="grid w-full gap-3 sm:grid-cols-2">
      <a href="#new-check" className={CARD}>
        <h2 className="text-xl font-medium">Check one track</h2>
        <p className="flex-1 text-base text-muted-foreground">
          Describe a single track and get an answer for the AI tool and for each platform.
        </p>
        <span aria-hidden="true" className="text-base text-neon-cyan">Fill in the form ↓</span>
      </a>
      <Link href="/catalog" className={CARD}>
        <h2 className="text-xl font-medium">Check a whole album</h2>
        <p className="flex-1 text-base text-muted-foreground">
          Fill in what the tracks share once, add the tracks, and check them together.
        </p>
        <span aria-hidden="true" className="text-base text-neon-cyan">Open the album form →</span>
      </Link>
    </section>
  );
}
