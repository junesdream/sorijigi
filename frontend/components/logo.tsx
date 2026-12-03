import icon from "@/app/icon.svg";

// The seal (낙관) next to the title: the same file as the favicon (app/icon.svg), so the two
// never drift apart. Decorative: the title next to it carries the name.
export function Logo({ className = "" }: { className?: string }) {
  return (
    // A plain <img>: an SVG needs no optimization, and next/image would not run it anyway.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={icon.src} alt="" aria-hidden="true" className={`neon-logo ${className}`} />
  );
}
