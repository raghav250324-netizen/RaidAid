import type { Benchmark } from "@/lib/types";

export interface ProofChip {
  label: string;
  value: string;
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Chips for the welcome card. Only numbers the benchmark measured; anything missing is left out. */
export function proofChips(b: Benchmark | null): ProofChip[] {
  if (!b) return [];
  const chips: ProofChip[] = [];
  const total = b.summary?.pipeline?.detection?.total;
  if (total?.recall != null) chips.push({ label: "Scout recall", value: pct(total.recall) });
  if (total?.precision != null)
    chips.push({ label: "Scout precision", value: pct(total.precision) });
  const repairs = b.images
    .map((i) => i.approaches?.pipeline?.plan?.validator_repairs)
    .filter((n): n is number => typeof n === "number");
  if (repairs.length) {
    chips.push({ label: "Validator repairs", value: String(repairs.reduce((a, n) => a + n, 0)) });
  }
  if (chips.length) chips.push({ label: "Data", value: b.mode === "replay" ? "Replay" : "Live" });
  return chips;
}
