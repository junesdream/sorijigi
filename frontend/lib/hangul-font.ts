import { Noto_Sans_KR } from "next/font/google";

// The Hangul font of the interface (app/globals.css puts it first on Korean pages and behind Geist
// everywhere else). Next's font data lists no Korean subset for it, so nothing is preloaded;
// Google's CSS still ships the Korean unicode-range files, and the browser fetches only the
// slices of the characters that are on the page. A variable font: one family for every weight.
export const notoSansKr = Noto_Sans_KR({
  variable: "--font-noto-kr",
  weight: "variable",
  display: "swap",
  preload: false,
});
