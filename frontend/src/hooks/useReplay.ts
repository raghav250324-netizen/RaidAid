import { useEffect, useRef, useState } from "react";
import { say, stopSpeaking } from "@/lib/raidCall";
import type { AttackScript } from "@/lib/types";

/** The Attack Blueprint's replay clock: plays the script in time (1x or 2x), optionally speaking each step as it is reached. */
export function useReplay(script: AttackScript | null) {
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<1 | 2>(1);
  const [voice, setVoice] = useState(false);
  const duration = script?.duration_s ?? 0;

  // Show the whole script once it exists.
  useEffect(() => {
    setTime(script?.duration_s ?? 0);
  }, [script?.duration_s]);

  // Advance the clock, and speak each step as it is reached.
  const timeRef = useRef(time);
  timeRef.current = time;
  useEffect(() => {
    if (!playing || !script) return;
    let last = performance.now();
    let prev = timeRef.current - 0.001;
    let raf = 0;
    const tick = (now: number) => {
      const next = Math.min(timeRef.current + ((now - last) / 1000) * speed, script.duration_s);
      last = now;
      if (voice)
        script.timeline
          .filter((s) => s.second > prev && s.second <= next)
          .forEach((s) => say(s.text));
      prev = next;
      setTime(next);
      if (next >= script.duration_s) return setPlaying(false);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, voice, script]);

  useEffect(() => {
    if (!playing || !voice) stopSpeaking();
  }, [playing, voice]);
  useEffect(() => () => stopSpeaking(), []);

  const togglePlay = () => {
    if (!playing && time >= duration) setTime(0);
    setPlaying(!playing);
  };
  /** Jump to a moment (stops playback). */
  const seek = (t: number) => {
    setPlaying(false);
    setTime(t);
  };

  return { time, playing, speed, voice, duration, togglePlay, seek, setSpeed, setVoice };
}
