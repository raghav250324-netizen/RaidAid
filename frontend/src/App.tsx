import { lazy, useEffect } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { JudgeDrawer } from "@/components/judge/JudgeDrawer";
import { runInView } from "@/components/judge/ScriptCoordinates";
import { Rail } from "@/components/shell/Rail";
import { Wordmark } from "@/components/shell/Logo";
import { useLastRun } from "@/hooks/useLastRun";
import { RouteBoundary } from "@/components/shell/RouteBoundary";

// Each page is its own chunk, downloaded when first opened, so the first screen loads less code.
const AttackBlueprint = lazy(() => import("@/pages/AttackBlueprint"));
const RoastMyBase = lazy(() => import("@/pages/RoastMyBase"));
const ScoutReview = lazy(() => import("@/pages/ScoutReview"));
const Rules = lazy(() => import("@/pages/Rules"));
const Village = lazy(() => import("@/pages/Village"));
const WarRoom = lazy(() => import("@/pages/WarRoom"));
const WarTargets = lazy(() => import("@/pages/WarTargets"));
const Welcome = lazy(() => import("@/pages/Welcome"));

const TITLES: [string, string][] = [
  ["/scout", "Scout"],
  ["/war-room", "War Room"],
  ["/blueprint", "Attack blueprint"],
  ["/village", "Village"],
  ["/targets", "War targets"],
  ["/roast", "Roast my base"],
  ["/rules", "Rules"],
];

export default function App() {
  const { pathname } = useLocation();
  const lastRun = useLastRun();
  useEffect(() => {
    const page = TITLES.find(([p]) => pathname.startsWith(p))?.[1];
    document.title = page ? `${page} - RaidAid` : "RaidAid - Four AI agents argue. You decide.";
  }, [pathname]);

  return (
    <TooltipProvider>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>
      <div className="flex h-svh">
        <Rail lastRun={lastRun} />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-[var(--topbar-height)] shrink-0 items-center gap-4 border-b border-border bg-surface px-4">
            <Link
              to="/"
              className="rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring"
              aria-label="RaidAid home"
            >
              <Wordmark />
            </Link>
            <div className="ml-auto">
              <JudgeDrawer runId={runInView(pathname)} />
            </div>
          </header>
          <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto outline-none">
            <RouteBoundary>
              <Routes>
                <Route path="/" element={<Welcome />} />
                <Route path="/scout" element={<ScoutReview />} />
                <Route path="/blueprint" element={<AttackBlueprint />} />
                <Route path="/blueprint/:runId" element={<AttackBlueprint />} />
                <Route path="/roast" element={<RoastMyBase />} />
                <Route path="/targets" element={<WarTargets />} />
                <Route path="/village" element={<Village />} />
                <Route path="/rules" element={<Rules />} />
                <Route path="/war-room" element={<WarRoom />} />
                <Route path="/war-room/:runId" element={<WarRoom />} />
                <Route path="*" element={<Navigate to="/scout" replace />} />
              </Routes>
            </RouteBoundary>
          </main>
          <footer className="shrink-0 border-t border-border px-4 py-2 text-[length:var(--text-xs)] text-muted-foreground">
            This material is unofficial and is not endorsed by Supercell. For more information see
            Supercell's Fan Content Policy: www.supercell.com/fan-content-policy
          </footer>
        </div>
      </div>
      <Toaster />
    </TooltipProvider>
  );
}
