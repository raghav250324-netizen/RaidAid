import { Progress } from "@/components/ui/progress";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Usage } from "@/lib/types";

/** Live model calls used out of the server's cap. All numbers are counted by the server. */
export function BudgetMeter({ usage }: { usage: Usage | null }) {
  if (!usage) return <span className="text-xs text-muted-foreground">Budget: Unknown</span>;
  const pct = Math.min(100, (usage.live_calls / usage.max_live_calls) * 100);
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <div
            className="w-36 space-y-1"
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
            tabIndex={0}
            aria-label={`Model budget: ${usage.live_calls} of ${usage.max_live_calls} live calls used`}
          />
        }
      >
        <div className="flex justify-between font-mono text-[11px] text-muted-foreground">
          <span>Budget</span>
          <span>
            {usage.live_calls}/{usage.max_live_calls}
          </span>
        </div>
        <Progress value={pct} className="h-1.5" aria-label="Live model calls used" />
      </TooltipTrigger>
      <TooltipContent>
        <p className="font-mono text-xs">
          {usage.live_calls} live · {usage.replayed_calls} replayed calls
          <br />
          {usage.input_tokens} tokens in · {usage.output_tokens} out
          {usage.budget && (
            <>
              <br />
              {usage.budget.calls_today} of {usage.budget.max_calls_per_day} calls today
            </>
          )}
          {usage.estimated_cost ? (
            <>
              <br />
              About {usage.estimated_cost.amount.toFixed(2)} {usage.estimated_cost.currency} (from
              your price table)
            </>
          ) : (
            <>
              <br />
              No price table set: calls and tokens only
            </>
          )}
          {usage.replay_mode && (
            <>
              <br />
              Server is in replay mode
            </>
          )}
        </p>
      </TooltipContent>
    </Tooltip>
  );
}
