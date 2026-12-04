import { describe, expect, it } from "vitest";
import { proofChips } from "@/lib/proof";
import type { Benchmark } from "@/lib/types";

const counts = { live_calls: 0, replayed_calls: 0, input_tokens: 0, output_tokens: 0 };
const total = (recall: number | null, precision: number | null) => ({
  found: 1,
  missed: 0,
  extra: 0,
  recall,
  precision,
});

function bench(over: Partial<Benchmark> = {}, repairs: number | undefined = 2): Benchmark {
  return {
    generated_at: "2030-01-01",
    mode: "replay",
    note: "",
    village_source: "x",
    skipped: [],
    images: [
      {
        name: "a.png",
        town_hall: 12,
        truth_items: 3,
        approaches: {
          pipeline: {
            detection: { per_label: {}, total: total(0.9, 0.8) },
            latency_s: 1,
            usage: counts,
            plan: { validator_errors: 0, validator_repairs: repairs },
          },
        },
      },
    ],
    summary: {
      pipeline: {
        images: 1,
        detection: { total: total(0.9, 0.8) },
        latency_s: 1,
        usage: counts,
        plans: 1,
        validator_errors: 0,
      },
    },
    ...over,
  } as Benchmark;
}

describe("proofChips", () => {
  it("shows nothing without a benchmark", () => {
    expect(proofChips(null)).toEqual([]);
  });

  it("shows measured numbers and labels replay data", () => {
    expect(proofChips(bench())).toEqual([
      { label: "Scout recall", value: "90%" },
      { label: "Scout precision", value: "80%" },
      { label: "Validator repairs", value: "2" },
      { label: "Data", value: "Replay" },
    ]);
  });

  it("hides a chip that was not measured", () => {
    const b = bench();
    delete b.images[0].approaches.pipeline.plan!.validator_repairs;
    b.summary.pipeline.detection.total = total(null, null);
    expect(proofChips(b)).toEqual([]);
  });
});
