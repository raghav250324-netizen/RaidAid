import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { proofChips, type ProofChip } from "@/lib/proof";

export const TAGLINE = "Four AI agents argue. You decide.";

export default function Welcome() {
  const [chips, setChips] = useState<ProofChip[]>([]);
  useEffect(() => {
    let live = true;
    // No benchmark (or the server is down): show no chips and no error. The card still works.
    api
      .benchmark()
      .then((b) => live && setChips(proofChips(b)))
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
      <Button nativeButton={false} render={<Link to="/scout" />} size="lg">
        Scout a base
      </Button>
    </section>
  );
}
