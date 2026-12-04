import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BudgetMeter } from "./BudgetMeter";
import { usage } from "@/test/fixtures";

describe("BudgetMeter", () => {
  it("says Unknown when the server has not reported usage", () => {
    render(<BudgetMeter usage={null} />);
    expect(screen.getByText("Budget: Unknown")).toBeInTheDocument();
  });

  it("shows live calls out of the cap, as counted by the server", () => {
    render(<BudgetMeter usage={usage({ live_calls: 3, max_live_calls: 10 })} />);
    expect(screen.getByText("3/10")).toBeInTheDocument();
    expect(screen.getByLabelText("Model budget: 3 of 10 live calls used")).toBeInTheDocument();
  });

  it("never draws the bar past full", () => {
    render(<BudgetMeter usage={usage({ live_calls: 15, max_live_calls: 10 })} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
  });
});
