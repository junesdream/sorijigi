"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type AudioJob = components["schemas"]["AudioJob"];

const POLL_MS = 1500;
const GIVE_UP_AFTER = 5; // failed requests in a row: the person is told and can reload

export const isActive = (job: AudioJob) => job.status === "queued" || job.status === "running";

// The audio check job of a run (AUDIO_MODE=check), kept fresh by polling while it is queued or
// running. Stage results show up one by one as the worker finishes them. `stalled` means the job
// could not be read any more (it is gone, or the API is unreachable): the last state stays.
// `onFinished` is called once when polling saw the job end, so the page can reload the run (a
// failed job lets the person upload again).
export function useAudioJob(
  initial: AudioJob, onFinished?: () => void,
): { job: AudioJob; stalled: boolean } {
  const [job, setJob] = useState(initial);
  const [stalled, setStalled] = useState(false);
  const active = isActive(job);
  const finished = useRef(onFinished);
  useEffect(() => {
    finished.current = onFinished;
  });

  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let failures = 0;

    async function poll() {
      try {
        const { data, response } = await api.GET("/runs/{run_id}/audio-jobs/{job_id}", {
          params: { path: { run_id: job.run_id, job_id: job.job_id } },
        });
        if (stopped) return;
        if (data) {
          failures = 0;
          setJob(data);
          if (!isActive(data)) {
            finished.current?.(); // finished: no more polling
            return;
          }
        } else if (response.status === 404 || response.status === 401) {
          setStalled(true);
          return;
        } else {
          failures += 1;
        }
      } catch {
        failures += 1;
      }
      if (stopped) return;
      if (failures >= GIVE_UP_AFTER) {
        setStalled(true);
        return;
      }
      timer = setTimeout(poll, POLL_MS);
    }

    timer = setTimeout(poll, POLL_MS);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [active, job.run_id, job.job_id]);

  return { job, stalled };
}
