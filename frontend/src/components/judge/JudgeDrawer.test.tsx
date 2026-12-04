import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { JudgeDrawer } from "@/components/judge/JudgeDrawer";
import { api } from "@/lib/api";

beforeEach(() => {
  vi.restoreAllMocks();
  // jsdom has no Web Animations API; the drawer's scroll area calls it.
  Element.prototype.getAnimations = () => [];
});

describe("JudgeDrawer", () => {
  it("says 'Not measured yet' and shows the command when no benchmark has run", async () => {
    vi.spyOn(api, "benchmark").mockResolvedValue({
      status: "not_measured",
      command: "cd backend; uv run python ../scripts/benchmark.py",
    });
    render(<JudgeDrawer />);
    fireEvent.click(screen.getByRole("button", { name: /judge view/i }));
    expect(await screen.findByText("Not measured yet")).toBeInTheDocument();
    expect(screen.getByText(/uv run python \.\.\/scripts\/benchmark\.py/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
