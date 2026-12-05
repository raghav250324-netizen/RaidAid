import { useState } from "react";
import { Gavel } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import { ScriptCoordinates } from "./ScriptCoordinates";
import { isNotMeasured, type Benchmark, type BenchmarkRun } from "@/lib/types";

const NAMES: Record<string, string> = {
  baseline: "Baseline (one prompt)",
  pipeline: "Our pipeline",
  roboflow: "Roboflow scout",
};
const name = (k: string) => NAMES[k] ?? k;
const pct = (v: number | null | undefined) =>
  v === null || v === undefined ? "Unknown" : `${(v * 100).toFixed(0)}%`;

type State =
  | { kind: "loading" }
  | { kind: "missing"; command: string }
  | { kind: "error"; message: string }
  | { kind: "ok"; data: Benchmark };

function Row({ label, cells }: { label: string; cells: (string | number)[] }) {
  return (
    <tr className="border-t border-border">
      <th scope="row" className="py-1.5 pr-3 text-left font-normal text-muted-foreground">
        {label}
      </th>
      {cells.map((c, i) => (
        <td key={i} className="py-1.5 pr-3 text-right font-mono">
          {c}
        </td>
      ))}
    </tr>
  );
}

function Table({ data }: { data: Benchmark }) {
  const keys = Object.keys(data.summary);
  const rows: [string, (k: string) => string | number][] = [
    ["Images", (k) => data.summary[k].images],
    ["Precision", (k) => pct(data.summary[k].detection.total.precision)],
    ["Recall", (k) => pct(data.summary[k].detection.total.recall)],
    [
      "Found / missed / extra",
      (k) => {
        const t = data.summary[k].detection.total;
        return `${t.found} / ${t.missed} / ${t.extra}`;
      },
    ],
    ["Latency, total (s)", (k) => data.summary[k].latency_s.toFixed(1)],
    [
      "Model calls (live + replayed)",
      (k) => `${data.summary[k].usage.live_calls} + ${data.summary[k].usage.replayed_calls}`,
    ],
    [
      "Tokens in / out (live calls)",
      (k) => `${data.summary[k].usage.input_tokens} / ${data.summary[k].usage.output_tokens}`,
    ],
    ["Plans validated", (k) => data.summary[k].plans],
    [
      "Validator errors in plans",
      (k) => (data.summary[k].plans ? data.summary[k].validator_errors : "Unknown"),
    ],
  ];
  return (
    <table className="w-full text-sm">
      <thead>
        <tr>
          <th />{" "}
          {keys.map((k) => (
            <th key={k} className="pb-2 text-right font-medium">
              {name(k)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, fn]) => (
          <Row key={label} label={label} cells={keys.map(fn)} />
        ))}
      </tbody>
    </table>
  );
}

function Repairs({ run }: { run: BenchmarkRun }) {
  const p = run.plan;
  if (!p)
    return (
      <p className="text-xs text-muted-foreground">
        No plan: no village was given to the benchmark.
      </p>
    );
  const cat = (c?: Record<string, number> | null) =>
    c
      ? Object.entries(c)
          .map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`)
          .join(", ")
      : "Unknown";
  return (
    <ul className="space-y-1 text-xs text-muted-foreground">
      {p.by_category && <li>Errors in its plan: {cat(p.by_category)}</li>}
      {p.first_draft_errors && <li>First draft errors: {cat(p.first_draft_errors)}</li>}
      {p.validator_repairs !== undefined && (
        <li>
          Errors repaired by the loop:{" "}
          <span className="font-mono text-foreground">{p.validator_repairs}</span>; left in the
          final plan: <span className="font-mono text-foreground">{p.validator_errors}</span>
        </li>
      )}
      {p.status && <li>Final status: {p.status}</li>}
    </ul>
  );
}

function Loop({ run }: { run: BenchmarkRun }) {
  const rounds = run.plan?.rounds ?? [];
  if (rounds.length === 0)
    return <p className="text-xs text-muted-foreground">No Critic loop was recorded.</p>;
  return (
    <ol className="space-y-2 text-xs">
      {rounds.map((r) => (
        <li key={r.round} className="rounded-lg border border-border p-2">
          <p className="font-medium">
            Round {r.round}{" "}
            <span className="text-muted-foreground">
              · verdict {r.verdict ?? "Unknown"} · {r.errors.length} validator error(s)
            </span>
          </p>
          {r.changed_fields.length > 0 && (
            <p className="text-muted-foreground">
              Changed from the previous round:{" "}
              <span className="font-mono">{r.changed_fields.join(", ")}</span>
            </p>
          )}
          {r.errors.map((e, i) => (
            <p key={i} className="text-danger">
              {e.field}: {e.text}
            </p>
          ))}
          {r.objections.map((o) => (
            <p key={o.id} className="text-muted-foreground">
              <span className="font-mono">{o.severity}</span> · {o.target_field}: {o.text}
            </p>
          ))}
        </li>
      ))}
    </ol>
  );
}

/** `runId`: the run on screen, if any; its attack-script coordinates are listed first. */
export function JudgeDrawer({ runId = null }: { runId?: string | null }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  const load = () => {
    setState({ kind: "loading" });
    api
      .benchmark()
      .then((data) =>
        setState(
          isNotMeasured(data) ? { kind: "missing", command: data.command } : { kind: "ok", data },
        ),
      )
      .catch((e) =>
        setState({
          kind: "error",
          message: e instanceof ApiError ? e.message : "Could not load the benchmark.",
        }),
      );
  };

  return (
    <Sheet onOpenChange={(open) => open && load()}>
      <SheetTrigger render={<Button variant="secondary" size="sm" className="ml-auto" />}>
        <Gavel /> Judge view
      </SheetTrigger>
      <SheetContent className="w-[720px] max-w-full sm:max-w-[720px]">
        <SheetHeader>
          <SheetTitle>Judge view</SheetTitle>
          <SheetDescription>
            Baseline (one vision prompt) against our pipeline on the same screenshots. Every number
            is measured by the benchmark script.
          </SheetDescription>
        </SheetHeader>
        <ScrollArea className="h-[calc(100vh-8rem)] px-4">
          {runId && (
            <section className="mb-6 space-y-2">
              <h3 className="font-medium">Attack script coordinates (0-1000 scale)</h3>
              <ScriptCoordinates runId={runId} />
            </section>
          )}
          {state.kind === "loading" && (
            <div className="space-y-2">
              <Skeleton className="h-6 w-2/3" />
              <Skeleton className="h-40" />
            </div>
          )}
          {state.kind === "error" && (
            <p role="alert" className="text-sm text-danger">
              {state.message}
            </p>
          )}
          {state.kind === "missing" && (
            <div className="space-y-2 text-sm">
              <p className="font-medium">Not measured yet</p>
              <p>
                No benchmark has been run. Put screenshots in{" "}
                <span className="font-mono">demo_pack/screenshots</span> with matching files in{" "}
                <span className="font-mono">demo_pack/ground_truth</span>, then run:
              </p>
              <pre className="whitespace-pre-wrap break-all rounded-lg border border-border bg-muted/20 p-2 font-mono text-xs">
                {state.command}
              </pre>
            </div>
          )}
          {state.kind === "ok" && (
            <div className="space-y-6 pb-6">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Badge variant="outline">{state.data.mode === "replay" ? "Replay" : "Live"}</Badge>
                <span>Run at {new Date(state.data.generated_at).toLocaleString()}</span>
                <span>· village: {state.data.village_source}</span>
              </div>
              <p className="text-xs text-muted-foreground">{state.data.note}</p>
              {Object.keys(state.data.summary).length === 0 ? (
                <p className="text-sm">No image had ground truth, so nothing was measured.</p>
              ) : (
                <Table data={state.data} />
              )}
              {state.data.skipped.length > 0 && (
                <ul className="text-xs text-warning">
                  {state.data.skipped.map((s) => (
                    <li key={s.name}>
                      Skipped {s.name}: {s.reason}
                    </li>
                  ))}
                </ul>
              )}
              {state.data.images.map((img) => (
                <section key={img.name} className="space-y-3">
                  <h3 className="font-medium">
                    {img.name}{" "}
                    <span className="text-xs font-normal text-muted-foreground">
                      Town Hall {img.town_hall} · {img.truth_items} real defenses
                    </span>
                  </h3>
                  {Object.entries(img.approaches).map(([k, run]) => (
                    <div key={k} className="rounded-xl border border-border p-3">
                      <p className="font-medium">{name(k)}</p>
                      {run.error ? (
                        <p className="text-sm text-danger">{run.error}</p>
                      ) : (
                        <div className="mt-1 space-y-2">
                          <p className="font-mono text-xs text-muted-foreground">
                            {run.latency_s.toFixed(1)} s · {run.usage.live_calls} live +{" "}
                            {run.usage.replayed_calls} replayed calls · {run.usage.input_tokens}/
                            {run.usage.output_tokens} tokens
                          </p>
                          <Repairs run={run} />
                          {k === "pipeline" && <Loop run={run} />}
                        </div>
                      )}
                    </div>
                  ))}
                </section>
              ))}
            </div>
          )}
        </ScrollArea>
      </SheetContent>
    </Sheet>
  );
}
