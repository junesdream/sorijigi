"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type AudioMode = components["schemas"]["Health"]["audio_mode"];

// GET /health says what the audio upload does (AUDIO_MODE): off, light (duration, format and
// tags) or full (similarity). Off until it says so, so a server without audio never shows any
// audio UI.
export function useAudioMode(): AudioMode {
  const [mode, setMode] = useState<AudioMode>("off");
  useEffect(() => {
    let active = true;
    api
      .GET("/health")
      .then(({ data }) => active && data && setMode(data.audio_mode))
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);
  return mode;
}
