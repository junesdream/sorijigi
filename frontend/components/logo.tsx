import soriSeal from "@/app/icon.svg";
import jigiSeal from "@/components/seals/jigi.svg";

const SEALS = { sori: soriSeal, jigi: jigiSeal };

// The pair of seals (낙관) around the title. "sori" (소리, white on red) is the same file as the
// favicon (app/icon.svg), so the two never drift apart; "jigi" (지기, red on dark with a red
// border) is for the header only. Decorative: the title next to them carries the name.
export function Logo({
  seal = "sori",
  className = "",
}: {
  seal?: keyof typeof SEALS;
  className?: string;
}) {
  return (
    // A plain <img>: an SVG needs no optimization, and next/image would not run it anyway.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={SEALS[seal].src} alt="" aria-hidden="true" className={`neon-logo ${className}`} />
  );
}
