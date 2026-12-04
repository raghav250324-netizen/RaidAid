import { Link } from "react-router-dom";
import { Ban, CircleCheck, CircleHelp, Minus } from "lucide-react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Run, RuleResult } from "@/lib/types";

const ICON: Record<RuleResult["status"], { icon: typeof Ban; cls: string; word: string }> = {
  passed: { icon: CircleCheck, cls: "text-success", word: "passed" },
  blocked: { icon: Ban, cls: "text-danger", word: "blocked" },
  unknown: { icon: CircleHelp, cls: "text-warning", word: "Unknown" },
  na: { icon: Minus, cls: "text-muted-foreground", word: "n/a" },
};
const TOP = {
  passed: "text-success border-success",
  blocked: "text-danger border-danger",
  unknown: "text-warning border-warning",
} as const;

/** "Rules check" on a plan: each of the player's rules as passed or blocked. */
export function RulesBadge({ run }: { run: Run | null }) {
  const check = run?.rules_check;
  if (!check) return null;
  const blocked = check.rules.filter((r) => r.status === "blocked").length;
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <span
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
            tabIndex={0}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring ${TOP[check.status]}`}
          />
        }
      >
        Rules check:{" "}
        {check.status === "passed"
          ? "all passed"
          : check.status === "blocked"
            ? `${blocked} blocked`
            : "some Unknown"}
      </TooltipTrigger>
      <TooltipContent className="max-w-md">
        <ul className="space-y-1">
          {check.rules.map((r) => {
            const { icon: Icon, cls, word } = ICON[r.status];
            return (
              <li key={r.rule} className="flex items-start gap-2">
                <Icon className={`mt-0.5 size-3.5 shrink-0 ${cls}`} aria-hidden />
                <span>
                  <span className="font-medium">{r.label}</span> <span className={cls}>{word}</span>
                  <span className="block text-muted-foreground">{r.detail}</span>
                </span>
              </li>
            );
          })}
        </ul>
        {run?.usage && (
          <p className="mt-2 font-mono text-[11px] text-muted-foreground">
            This run: {run.usage.live_calls} live + {run.usage.replayed_calls} replayed calls,{" "}
            {run.usage.input_tokens + run.usage.output_tokens} tokens.
          </p>
        )}
        <p className="mt-1 text-[11px]">
          <Link className="underline" to="/rules">
            Edit the rules
          </Link>
        </p>
      </TooltipContent>
    </Tooltip>
  );
}
