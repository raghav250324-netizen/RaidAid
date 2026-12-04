import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { proofChips, type ProofChip } from "@/lib/proof";
import { isNotMeasured } from "@/lib/types";

export const TAGLINE = "Four AI agents argue. You decide.";

export default function Welcome() {
  const [chips, setChips] = useState<ProofChip[]>([]);
  const [command, setCommand] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    // Not measured yet: no chips, just the command. Server down: nothing extra, no error. The card still works.
    api
      .benchmark()
      .then((b) => {
        if (!live) return;
        if (isNotMeasured(b)) setCommand(b.command);
        else setChips(proofChips(b));
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);

  return (
    <section className="mx-auto flex max-w-2xl flex-col items-start gap-6 px-6 py-16">
      <h1 className="font-title text-[length:var(--text-title)] font-semibold leading-tight">
        {TAGLINE}
      </h1>
      <p className="text-muted-foreground">
        RaidAid checks your real army, argues it out, and lets you overrule it.
      </p>
      {chips.length > 0 && (
        <ul aria-label="Measured results" className="flex flex-wrap gap-2">
          {chips.map((c) => (
            <li
              key={c.label}
              className="rounded-lg border border-border bg-surface px-3 py-1 text-[length:var(--text-xs)]"
            >
              <span className="text-muted-foreground">{c.label} </span>
              <span className="font-mono text-foreground">{c.value}</span>
            </li>
          ))}
        </ul>
      )}
      {command && (
        <div className="space-y-1 text-[length:var(--text-xs)]">
          <p className="text-muted-foreground">Not measured yet. To measure:</p>
          <pre className="whitespace-pre-wrap break-all rounded-lg border border-border bg-surface p-2 font-mono">
            {command}
          </pre>
        </div>
      )}
      <Button nativeButton={false} render={<Link to="/scout" />} size="lg">
        Scout a base
      </Button>
    </section>
  );
}
