import { Dokdo, Orbitron } from "next/font/google";

// Fonts of the synthwave theme (app/synthwave.css), loaded once by the root layout.
// Orbitron: headings.
export const orbitron = Orbitron({
  variable: "--font-orbitron",
  subsets: ["latin"],
  display: "swap",
});

// Dokdo (a Korean brush hand): the title "소리지기" only. Next's font data lists no Korean subset
// for it, so no subset is preloaded; Google's CSS still ships the Korean unicode-range files,
// which the browser fetches when the title is drawn.
export const dokdo = Dokdo({
  variable: "--font-dokdo",
  weight: "400",
  display: "swap",
  preload: false,
});
