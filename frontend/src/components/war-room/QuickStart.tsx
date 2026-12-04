import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const STEPS = [
  {
    n: 1,
    title: "Enter your tags",
    text: "Your player tag and your clan tag, on the Village page. Tags look like #2PP.",
    to: "/village",
    cta: "Open Village",
  },
  {
    n: 2,
    title: "Upload or live-scan a base",
    text: "Drop, paste or choose a war-scout screenshot, or share the emulator window with Live scout and scan a frame. Then check the boxes and confirm.",
    to: "/scout",
    cta: "Open Scout",
  },
  {
    n: 3,
    title: "Paste a village export",
    text: "Paste the JSON from the in-game village export on the Village page. It gives builders, laboratory and hero timers. Without it they are Unknown.",
    to: "/village",
    cta: "Open Village",
  },
] as const;

/** Judge quick start: the three things to do, each with a link to where it happens. */
export function QuickStart() {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-base">Judge quick start</CardTitle>
        <p className="text-xs text-muted-foreground">
          Three steps to see a battle plan and an upgrade plan on your own data.
        </p>
      </CardHeader>
      <CardContent>
        <ol className="space-y-4">
          {STEPS.map((s) => (
            <li key={s.n} className="flex gap-3">
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full border border-border font-mono text-xs">
                {s.n}
              </span>
              <div className="min-w-0 flex-1 space-y-1">
                <p className="text-sm font-medium">{s.title}</p>
                <p className="text-sm text-muted-foreground">{s.text}</p>
                <Button
                  nativeButton={false}
                  variant="secondary"
                  size="sm"
                  render={<Link to={s.to} />}
                >
                  {s.cta}
                </Button>
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-4 text-xs text-muted-foreground">
          No API key or no network? Set REPLAY=1 in backend/.env to use saved player data and
          recorded model responses; the app labels it Replay.
        </p>
      </CardContent>
    </Card>
  );
}
