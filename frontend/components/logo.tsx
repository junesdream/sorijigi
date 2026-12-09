import soriSeal from "@/app/icon.svg";
import jigiSeal from "@/components/seals/jigi.svg";

const SEALS = { sori: soriSeal, jigi: jigiSeal };

// The pair of seals (낙관) around the title. "sori" (소리, white on red) is the same file as the
// favicon (app/icon.svg), so the two never drift apart; "jigi" (지기, red on dark with a red
// border) is for the header only. Decorative: the title next to them carries the name.
//
// `waves` (the 소리 seal, "sound"): three rings pulse slowly outward from it. Only CSS
// (synthwave.css, `.sound-ring`); with reduced motion they are not drawn.
export function Logo({
  seal = "sori",
  className = "",
  waves = false,
}: {
  seal?: keyof typeof SEALS;
  className?: string;
  waves?: boolean;
}) {
  const image = (
    // A plain <img>: an SVG needs no optimization, and next/image would not run it anyway.
    // eslint-disable-next-line @next/next/no-img-element
    <img src={SEALS[seal].src} alt="" aria-hidden="true" className={`neon-logo ${className}`} />
  );
  if (!waves) return image;
  return (
    <span className="sound-waves" data-testid="sound-waves">
      <span className="sound-ring" aria-hidden="true" />
      <span className="sound-ring" aria-hidden="true" />
      <span className="sound-ring" aria-hidden="true" />
      {image}
    </span>
  );
}
