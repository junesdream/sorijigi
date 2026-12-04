import Link from "next/link";

// What the app offers, one line and one link each. The check form is on the same page (the
// `#new-check` anchor in app/page.tsx); the upload pack has no page of its own: it is made on a
// run page after a human approved the report, so its card leads to a new check.
const FEATURES = [
  {
    title: "Single check",
    line: "Describe one track and get a sourced verdict per platform.",
    href: "#new-check",
    link: "Check a track",
  },
  {
    title: "Catalog",
    line: "Upload a CSV and check a whole release in one queue.",
    href: "/catalog",
    link: "Upload a catalog",
  },
  {
    title: "Upload pack",
    line: "After approval: disclosure text and a checklist per platform.",
    href: "#new-check",
    link: "Start with a check",
  },
  {
    title: "Policy watcher",
    line: "See whether the stored policy snapshots are still current.",
    href: "/policies",
    link: "Open the watcher",
  },
] as const;

export function FeatureCards() {
  return (
    <section aria-label="What you can do" className="w-full">
      <ul className="grid gap-3 sm:grid-cols-2">
        {FEATURES.map(({ title, line, href, link }) => (
          <li key={title} className="neon-box flex flex-col gap-2 rounded-lg p-4 text-left">
            <h3 className="text-base font-medium">{title}</h3>
            <p className="flex-1 text-sm text-muted-foreground">{line}</p>
            <Link
              href={href}
              className="w-fit rounded text-sm underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {link} →
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
