"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

// GET /health says whether the audio feature is on (AUDIO_ENABLED). Off until it says so, so a
// server without audio never shows any audio UI.
export function useAudioEnabled(): boolean {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    let active = true;
    api
      .GET("/health")
      .then(({ data }) => active && setEnabled(data?.audio_enabled === true))
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);
  return enabled;
}
