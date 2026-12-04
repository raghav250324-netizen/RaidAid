import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WeakPoints } from "@/components/scout/ScoutPanels";
import type { WeakPoint } from "@/lib/types";

const weak: WeakPoint = {
  title: "Open bottom",
  entry_zone: "6",
  reason: "Only one defense on this side.",
  box_ids: ["c2"],
  cited_counts: [{ side: "6", total: 1 }],
};

describe("WeakPoints card", () => {
  it("separates its parts with a middle dot and shows no mojibake", () => {
    render(<WeakPoints weakPoints={[weak]} onHover={() => {}} />);
    const card = screen.getByText("Open bottom").closest("li");
    expect(card).not.toBeNull();
    const text = card?.textContent ?? "";
    expect(text).toContain("cites c2 · counts 6:1");
    expect(text).not.toMatch(/[ÂÃâ]/);
  });
});
