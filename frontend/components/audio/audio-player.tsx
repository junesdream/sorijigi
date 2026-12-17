"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

// A browser player for a file the person picked. The object URL points at the file in this
// browser only (nothing is uploaded for it). It is made in the effect, set on the element
// through the ref and released in the cleanup, so a second run of the effect (StrictMode) or a
// new file never leaves a URL behind. Not printed.
export function AudioPlayer({ file }: { file: File }) {
  const t = useTranslations("audio.player");
  const ref = useRef<HTMLAudioElement>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const objectUrl = URL.createObjectURL(file);
    element.src = objectUrl;
    return () => {
      element.removeAttribute("src"); // stop loading before the URL is released
      element.load();
      URL.revokeObjectURL(objectUrl);
    };
  }, [file]);
  return (
    <audio
      ref={ref}
      controls
      preload="metadata"
      className="w-full print:hidden"
      data-testid="audio-player"
    >
      {t("unsupported")}
    </audio>
  );
}
