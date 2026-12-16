import type { CSSProperties, ReactNode } from "react";

import "./equalizer.css";

const BARS = [0, 1, 2, 3, 4];

type Size = "xs" | "sm" | "md";

// The loader of the app: a bouncing level meter. Decorative (the text next to it says what is
// going on), so it is hidden from screen readers; use <Loading> when there is no other text.
// `tone="current"` takes the text colour (inside a button), `"neon"` is multicoloured.
export function Equalizer({
  size = "sm",
  tone = "current",
  className = "",
}: {
  size?: Size;
  tone?: "current" | "neon";
  className?: string;
}) {
  return (
    <span className={`eq ${className}`} data-size={size} data-tone={tone} aria-hidden="true">
      {BARS.map((i) => (
        <span key={i} className="eq-bar" style={{ "--i": i } as CSSProperties} />
      ))}
    </span>
  );
}

// A loading state on its own, e.g. a page waiting for its data. Announced politely.
export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <p role="status" className="flex items-center gap-3 text-base text-muted-foreground">
      <Equalizer size="md" tone="neon" />
      {children}
    </p>
  );
}
