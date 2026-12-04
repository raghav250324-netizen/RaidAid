import { NavLink } from "react-router-dom";
import {
  Crosshair,
  Flame,
  Hammer,
  ScanLine,
  SlidersHorizontal,
  Swords,
  Target,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

interface Item {
  to: string;
  label: string;
  icon: LucideIcon;
}

/** Slim left rail. The War Room and the Blueprint open on the last run you looked at. */
export function Rail({ lastRun }: { lastRun: string | null }) {
  const items: Item[] = [
    { to: "/scout", label: "Scout", icon: ScanLine },
    { to: lastRun ? `/war-room/${lastRun}` : "/war-room", label: "War Room", icon: Swords },
    { to: lastRun ? `/blueprint/${lastRun}` : "/blueprint", label: "Blueprint", icon: Crosshair },
    { to: "/village", label: "Village", icon: Hammer },
    { to: "/targets", label: "Targets", icon: Target },
    { to: "/roast", label: "Roast", icon: Flame },
    { to: "/rules", label: "Rules", icon: SlidersHorizontal },
  ];
  return (
    <nav
      aria-label="Main"
      className="flex w-[var(--rail-width)] shrink-0 flex-col items-stretch gap-1 border-r border-border bg-surface px-1 py-2"
    >
      {items.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={label}
          to={to}
          className={({ isActive }) =>
            `flex flex-col items-center gap-1 whitespace-nowrap rounded-lg px-1 py-2 text-[length:var(--text-xs)] outline-none transition-colors duration-[var(--dur)] ease-out focus-visible:ring-2 focus-visible:ring-ring ${
              isActive
                ? "bg-raised text-foreground"
                : "text-muted-foreground hover:bg-raised hover:text-foreground"
            }`
          }
        >
          <Icon className="size-5" aria-hidden />
          {label}
        </NavLink>
      ))}
    </nav>
  );
}
