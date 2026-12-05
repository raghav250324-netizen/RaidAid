import { Pause, Play, Volume2, VolumeX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Toggle } from "@/components/ui/toggle";
import { raidCallSupported } from "@/lib/raidCall";
import { fmtTime } from "@/components/blueprint/ScriptTimeline";

interface Props {
  playing: boolean;
  time: number;
  duration: number;
  speed: 1 | 2;
  voice: boolean;
  onToggle: () => void;
  onSeek: (t: number) => void;
  onSpeed: (s: 1 | 2) => void;
  onVoice: (v: boolean) => void;
}

export function ReplayBar({
  playing,
  time,
  duration,
  speed,
  voice,
  onToggle,
  onSeek,
  onSpeed,
  onVoice,
}: Props) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-border bg-surface px-3 py-2">
      <Button size="sm" onClick={onToggle} aria-label={playing ? "Pause replay" : "Play replay"}>
        {playing ? (
          <>
            <Pause /> Pause
          </>
        ) : (
          <>
            <Play /> Play
          </>
        )}
      </Button>
      <span className="w-12 text-right font-mono text-xs tabular-nums">{fmtTime(time)}</span>
      <input
        type="range"
        min={0}
        max={Math.max(duration, 1)}
        step={0.1}
        value={Math.min(time, duration)}
        onChange={(e) => onSeek(Number(e.target.value))}
        aria-label="Replay position"
        className="h-2 flex-1 cursor-pointer accent-primary"
      />
      <span className="w-12 font-mono text-xs tabular-nums text-muted-foreground">
        {fmtTime(duration)}
      </span>
      <div role="group" aria-label="Speed" className="flex rounded-lg border border-border p-0.5">
        <Toggle
          size="sm"
          pressed={speed === 1}
          onPressedChange={() => onSpeed(1)}
          aria-label="1x, normal speed"
        >
          1x
        </Toggle>
        <Toggle
          size="sm"
          pressed={speed === 2}
          onPressedChange={() => onSpeed(2)}
          aria-label="2x, double speed"
        >
          2x
        </Toggle>
      </div>
      <Toggle
        size="sm"
        variant="outline"
        pressed={voice}
        onPressedChange={onVoice}
        disabled={!raidCallSupported()}
        aria-label="Raid Call voice"
        title={raidCallSupported() ? "Read each step aloud" : "This browser cannot speak"}
      >
        {voice ? <Volume2 /> : <VolumeX />} Voice
      </Toggle>
    </div>
  );
}
