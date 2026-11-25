"use client";

import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { RunEventSchema, type RunEvent } from "./event-schema";

export type StreamConnectionState = "idle" | "connected" | "reconnecting" | "offline";

export function useRunEvents(
  projectId: string | null,
  runId: string | null,
  initialSeq: number,
  enabled: boolean,
): { events: RunEvent[]; connectionState: StreamConnectionState } {
  const queryClient = useQueryClient();
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [streamState, setStreamState] = useState<StreamConnectionState>("reconnecting");

  useEffect(() => {
    if (!projectId || !runId || !enabled) {
      return;
    }

    let cursor = Math.max(0, initialSeq);
    const url = `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}/events?after=${cursor}`;
    const source = new EventSource(url, { withCredentials: true });

    const invalidateAll = () => {
      void queryClient.invalidateQueries({ queryKey: ["run", projectId, runId] });
      void queryClient.invalidateQueries({ queryKey: ["runs", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["evidence", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["experiments", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["sections", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    };

    const handleUpdate = (raw: MessageEvent<string>) => {
      try {
        const parsed = RunEventSchema.parse(JSON.parse(raw.data));
        if (parsed.run_id !== runId || parsed.seq <= cursor) {
          return;
        }
        cursor = parsed.seq;
        setEvents((prev) => {
          if (prev.some((e) => e.seq === parsed.seq)) {
            return prev;
          }
          const next = [...prev, parsed];
          return next.slice(-200);
        });
        invalidateAll();
      } catch {
        invalidateAll();
      }
    };

    source.addEventListener("update", handleUpdate as EventListener);
    source.onopen = () => {
      setStreamState("connected");
      invalidateAll();
    };
    source.onerror = () => {
      setStreamState(source.readyState === EventSource.CLOSED ? "offline" : "reconnecting");
      invalidateAll();
    };

    return () => {
      source.removeEventListener("update", handleUpdate as EventListener);
      source.close();
    };
  }, [projectId, runId, initialSeq, enabled, queryClient]);

  const connectionState: StreamConnectionState =
    !projectId || !runId || !enabled ? "idle" : streamState;

  return { events, connectionState };
}
