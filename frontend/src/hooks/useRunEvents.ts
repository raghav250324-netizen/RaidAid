import { useCallback, useEffect, useRef, useState } from "react";
import type { AgentEvent } from "@/lib/types";

export type Connection = "connecting" | "live" | "reconnecting" | "closed";

/** Streams a run's events over /ws/runs/{id}. The server sends past events first, then new ones. */
export function useRunEvents(runId: string | undefined) {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [connection, setConnection] = useState<Connection>("connecting");
  const seen = useRef(new Set<number>());

  const add = useCallback((event: AgentEvent) => {
    if (seen.current.has(event.id)) return;
    seen.current.add(event.id);
    setEvents((prev) => [...prev, event]);
  }, []);

  useEffect(() => {
    seen.current = new Set();
    setEvents([]);
    if (!runId) return;
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let stopped = false;

    const connect = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${scheme}://${location.host}/ws/runs/${runId}`);
      socket.onopen = () => setConnection("live");
      socket.onmessage = (m: MessageEvent<string>) => add(JSON.parse(m.data) as AgentEvent);
      socket.onclose = () => {
        if (stopped) return;
        setConnection("reconnecting");
        retry = window.setTimeout(connect, 1500);
      };
    };
    setConnection("connecting");
    connect();
    return () => {
      stopped = true;
      window.clearTimeout(retry);
      socket?.close();
      setConnection("closed");
    };
  }, [runId, add]);

  return { events, connection };
}
