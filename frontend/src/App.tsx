import { Link, NavLink, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { JudgeDrawer } from "@/components/judge/JudgeDrawer";
import RoastMyBase from "@/pages/RoastMyBase";
import ScoutReview from "@/pages/ScoutReview";
import AttackBlueprint from "@/pages/AttackBlueprint";
import WarRoom from "@/pages/WarRoom";
import WarTargets from "@/pages/WarTargets";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring ${isActive ? "bg-primary/20 text-foreground" : "text-muted-foreground hover:text-foreground"}`;

export default function App() {
  return (
    <TooltipProvider>
      <div className="flex min-h-svh flex-col">
        <header className="border-b border-border bg-card">
          <nav className="mx-auto flex max-w-[1600px] items-center gap-2 px-4 py-2 md:px-6" aria-label="Main">
            <Link to="/" className="mr-4 font-title text-lg outline-none focus-visible:ring-2 focus-visible:ring-ring">War Council</Link>
            <NavLink to="/scout" className={navClass}>Scout review</NavLink>
            <NavLink to="/war-room" className={navClass}>War Room</NavLink>
            <NavLink to="/blueprint" className={navClass}>Attack blueprint</NavLink>
            <NavLink to="/roast" className={navClass}>Roast my base</NavLink>
            <NavLink to="/targets" className={navClass}>War targets</NavLink>
            <JudgeDrawer />
          </nav>
        </header>
        <main className="flex-1">
          <Routes>
            <Route path="/" element={<Navigate to="/scout" replace />} />
            <Route path="/scout" element={<ScoutReview />} />
            <Route path="/blueprint" element={<AttackBlueprint />} />
            <Route path="/blueprint/:runId" element={<AttackBlueprint />} />
            <Route path="/roast" element={<RoastMyBase />} />
            <Route path="/targets" element={<WarTargets />} />
            <Route path="/war-room" element={<WarRoom />} />
            <Route path="/war-room/:runId" element={<WarRoom />} />
            <Route path="*" element={<Navigate to="/scout" replace />} />
          </Routes>
        </main>
        <footer className="border-t border-border px-4 py-3 text-center text-xs text-muted-foreground">
          This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy: www.supercell.com/fan-content-policy
        </footer>
      </div>
      <Toaster />
    </TooltipProvider>
  );
}
