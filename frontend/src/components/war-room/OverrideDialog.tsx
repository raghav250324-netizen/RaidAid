import { useState } from "react";
import { toast } from "sonner";
import { Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import type { Run } from "@/lib/types";

/** Lets you edit one field of the plan. The server re-checks it with the code validators and the Critic. */
export function OverrideDialog({ run }: { run: Run | null }) {
  const [open, setOpen] = useState(false);
  const [field, setField] = useState("");
  const [value, setValue] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const isVillage = run?.kind === "village";
  const current: Record<string, unknown> = isVillage
    ? { ranking: run?.ranking }
    : (run?.plan ?? {});
  const fields = Object.keys(current).filter((f) => f !== "answers");
  const blocked = !run || (!isVillage && !run.plan);

  const choose = (f: string) => {
    setField(f);
    setValue(JSON.stringify(current[f], null, 2));
    setError(null);
  };

  const submit = async () => {
    if (!run) return;
    let parsed: unknown;
    try {
      parsed = JSON.parse(value);
    } catch {
      return setError('The value is not valid JSON. Strings need quotes, for example "3".');
    }
    setBusy(true);
    try {
      if (run.status === "running") {
        // an override needs a stopped run: pause it, wait for the stop, then send
        await api.pause(run.id);
        let state = "running";
        for (let i = 0; i < 40 && state === "running"; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          state = (await api.run(run.id)).status;
        }
        if (state === "running")
          throw new ApiError(
            "The run is still working on its current step. Try again in a moment.",
            409,
          );
      }
      await api.override(run.id, field, parsed, note);
      toast.success("Override sent. The validators and the Critic are re-checking it.");
      setOpen(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send the override.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button
            variant="secondary"
            size="sm"
            disabled={blocked}
            title={
              blocked
                ? "There is no plan to override yet"
                : run?.status === "running"
                  ? "Pauses the run, then applies your edit"
                  : undefined
            }
          />
        }
      >
        <Pencil /> Override
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Override the plan</DialogTitle>
          <DialogDescription>
            Change one field. It goes back through the code checks and the Critic. The Strategist
            will not rewrite your edit.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-2">
            <Label htmlFor="override-field">Field</Label>
            <Select value={field} onValueChange={(v) => v && choose(v)}>
              <SelectTrigger id="override-field" className="w-full">
                <SelectValue placeholder="Choose a field" />
              </SelectTrigger>
              <SelectContent>
                {fields.map((f) => (
                  <SelectItem key={f} value={f}>
                    {f}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="override-value">New value (JSON)</Label>
            <Textarea
              id="override-value"
              className="min-h-40 font-mono text-xs"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              disabled={!field}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="override-note">Why (optional)</Label>
            <Input id="override-note" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button onClick={() => void submit()} disabled={!field || busy}>
            {busy ? "Sending…" : "Send override"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
