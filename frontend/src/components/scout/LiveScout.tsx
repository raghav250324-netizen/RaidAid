import { useCallback, useEffect, useRef, useState } from "react";
import { MonitorUp, ScanLine, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Toggle } from "@/components/ui/toggle";
import { api, ApiError } from "@/lib/api";
import type { ScoutMap } from "@/lib/types";

const MIN_INTERVAL_S = 10; // below this the model budget would drain in minutes

interface Scan {
  at: string;
  map: ScoutMap;
  frame: File;
}

interface Props {
  townHall: number | null; // null = not entered yet
  onOpen: (map: ScoutMap, frame: File) => void;
}

/** Live scout: share the emulator or phone-mirror window, then scan one frame (or one every N seconds). Stops when the budget cap is hit. */
export function LiveScout({ townHall, onOpen }: Props) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const busy = useRef(false);
  const [sharing, setSharing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [auto, setAuto] = useState(false);
  const [every, setEvery] = useState("30");
  const [scans, setScans] = useState<Scan[]>([]);
  const supported = typeof navigator !== "undefined" && !!navigator.mediaDevices?.getDisplayMedia;

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setSharing(false);
    setAuto(false);
  }, []);
  useEffect(() => stop, [stop]);

  const start = async () => {
    setError(null);
    try {
      const s = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      stream.current = s;
      s.getVideoTracks()[0].addEventListener("ended", stop); // the player stopped sharing from the browser bar
      setSharing(true);
      requestAnimationFrame(() => {
        if (video.current) {
          video.current.srcObject = s;
          void video.current.play();
        }
      });
    } catch {
      setError(
        "Screen share was cancelled or blocked. Click Live scout again and choose the emulator or phone-mirror window.",
      );
    }
  };

  const grab = async (): Promise<File | null> => {
    const v = video.current;
    if (!v || !v.videoWidth) return null;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")!.drawImage(v, 0, 0);
    const blob = await new Promise<Blob | null>((r) => canvas.toBlob(r, "image/jpeg", 0.9));
    return blob ? new File([blob], "live-frame.jpg", { type: "image/jpeg" }) : null;
  };

  const scanFrame = useCallback(async (): Promise<boolean> => {
    if (busy.current) return true;
    if (!townHall) {
      setError("Enter the enemy Town Hall level first.");
      return false;
    }
    busy.current = true;
    setScanning(true);
    try {
      const usage = await api.usage().catch(() => null);
      if (usage && (usage.blocked || usage.live_calls >= usage.max_live_calls)) {
        setError(
          usage.blocked_reason ??
            "The model call budget is used up, so scanning stopped. Restart the server or raise the cap in Rules.",
        );
        return false;
      }
      const frame = await grab();
      if (!frame) {
        setError("No picture from the shared window yet. Wait a second and try again.");
        return false;
      }
      const map = await api.createScout(frame, townHall);
      setScans((prev) =>
        [{ at: new Date().toLocaleTimeString(), map, frame }, ...prev].slice(0, 5),
      );
      setError(null);
      return true;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The scan failed. Try again.");
      return false; // any failure (including a budget cap) stops auto-scan
    } finally {
      busy.current = false;
      setScanning(false);
    }
  }, [townHall]);

  useEffect(() => {
    if (!auto || !sharing) return;
    const seconds = Math.max(MIN_INTERVAL_S, Number(every) || MIN_INTERVAL_S);
    const timer = window.setInterval(async () => {
      if (!(await scanFrame())) setAuto(false);
    }, seconds * 1000);
    return () => window.clearInterval(timer);
  }, [auto, sharing, every, scanFrame]);

  if (!supported)
    return (
      <p className="text-xs text-muted-foreground">
        Live scout needs a browser that can share a screen (Chrome or Edge). Upload a screenshot
        instead.
      </p>
    );

  return (
    <div className="space-y-3">
      {!sharing ? (
        <Button variant="secondary" onClick={() => void start()}>
          <MonitorUp /> Live scout
        </Button>
      ) : (
        <div className="space-y-2">
          <video
            ref={video}
            muted
            playsInline
            className="max-h-56 w-full rounded-lg border border-border bg-bg object-contain"
            aria-label="Shared window preview"
          />
          <div className="flex flex-wrap items-end gap-2">
            <Button onClick={() => void scanFrame()} disabled={scanning}>
              <ScanLine /> {scanning ? "Scanning…" : "Scan this frame"}
            </Button>
            <Toggle
              variant="outline"
              pressed={auto}
              onPressedChange={setAuto}
              disabled={scanning && !auto}
            >
              Auto-scan
            </Toggle>
            <div className="space-y-1">
              <Label htmlFor="every" className="text-xs">
                every (seconds, at least {MIN_INTERVAL_S})
              </Label>
              <Input
                id="every"
                className="w-20"
                inputMode="numeric"
                value={every}
                onChange={(e) => setEvery(e.target.value)}
              />
            </div>
            <Button variant="ghost" onClick={stop}>
              <Square /> Stop sharing
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            Auto-scan uses one model call per frame and stops by itself when the call budget is used
            up.
          </p>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {scans.length > 0 && (
        <ul className="space-y-1 text-sm" aria-label="Live scans">
          {scans.map((s) => (
            <li
              key={s.map.id + s.at}
              className="flex items-center justify-between gap-2 rounded-lg border border-border px-2 py-1"
            >
              <span>
                <span className="font-mono text-xs text-muted-foreground">{s.at}</span>{" "}
                {s.map.items.length} detections{s.map.cached ? " (same frame as before)" : ""}
              </span>
              <Button size="sm" variant="secondary" onClick={() => onOpen(s.map, s.frame)}>
                Review this scan
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
