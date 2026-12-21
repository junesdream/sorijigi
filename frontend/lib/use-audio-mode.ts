"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type AudioMode = components["schemas"]["Health"]["audio_mode"];
export type AudioServer = { mode: AudioMode; excerptsSent: boolean };

// GET /health says what the audio upload does (AUDIO_MODE): off, light (duration, format and
// tags) or full (similarity), and whether the check sends excerpts of the audio to a recognition
// service (stage A2). Off until it says so, so a server without audio never shows any audio UI.
export function useAudioServer(): AudioServer {
  const [server, setServer] = useState<AudioServer>({ mode: "off", excerptsSent: false });
  useEffect(() => {
    let active = true;
    api
      .GET("/health")
      .then(({ data }) => {
        if (active && data) {
          setServer({ mode: data.audio_mode, excerptsSent: data.audio_excerpts_sent ?? false });
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);
  return server;
}

export function useAudioMode(): AudioMode {
  return useAudioServer().mode;
}
