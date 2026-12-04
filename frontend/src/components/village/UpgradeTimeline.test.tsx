import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { UpgradeTimeline } from "./UpgradeTimeline";
import { api, ApiError } from "@/lib/api";
import { run } from "@/test/fixtures";
import type { Run } from "@/lib/types";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
import { toast } from "sonner";

const village: Run = run({
  kind: "village",
  status: "approved",
  ranking: [
    { key: "hero:Barbarian King", reason: "Heroes first." },
    { key: "lab:Giant", reason: "Lab is idle." },
  ],
  schedule: {
    now: "2030-01-01T00:00:00Z",
    horizon_end: "2030-01-02T00:00:00Z",
    war_windows: [],
    lanes: [
      {
        id: "hero:king",
        kind: "hero",
        name: "Barbarian King",
        jobs: [
          {
            key: "hero:Barbarian King",
            item: "Barbarian King",
            from_level: 10,
            to_level: 11,
            start: "2030-01-01T00:00:00Z",
            end: "2030-01-01T12:00:00Z",
            hours: 12,
            cost: null,
            existing: false,
          },
        ],
        idle_gaps: [],
        idle_hours: 0,
      },
    ],
    unknowns: [],
    assumptions: [],
    skipped: [],
    rule_checks: [],
  },
});

beforeEach(() => vi.clearAllMocks());

describe("UpgradeTimeline", () => {
  it("draws one lane per builder, lab or hero and the ranking, best first", () => {
    render(<UpgradeTimeline run={village} />);
    expect(screen.getByRole("group", { name: "Upgrade timeline" })).toBeInTheDocument();
    expect(screen.getAllByText("Barbarian King").length).toBeGreaterThan(0);
    expect(screen.getByText("Heroes first.")).toBeInTheDocument();
    expect(screen.getByText("Lab is idle.")).toBeInTheDocument();
  });

  it("keeps Re-plan disabled until the player pins or vetoes something", () => {
    render(<UpgradeTimeline run={village} />);
    const replan = screen.getByRole("button", { name: /Re-plan with my pins/ });
    expect(replan).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Pin lab:Giant" }));
    expect(replan).toBeEnabled();
  });

  it("pins and vetoes exclude each other", () => {
    render(<UpgradeTimeline run={village} />);
    fireEvent.click(screen.getByRole("button", { name: "Pin lab:Giant" }));
    expect(screen.getByRole("button", { name: "Unpin lab:Giant" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    fireEvent.click(screen.getByRole("button", { name: "Veto lab:Giant" }));
    expect(screen.getByRole("button", { name: "Pin lab:Giant" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(screen.getByRole("button", { name: "Remove the veto on lab:Giant" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("sends the constraints and confirms", async () => {
    const send = vi.spyOn(api, "setConstraints").mockResolvedValue({});
    render(<UpgradeTimeline run={village} />);
    fireEvent.click(screen.getByRole("button", { name: "Pin lab:Giant" }));
    fireEvent.click(screen.getByRole("button", { name: /Re-plan with my pins/ }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("r1", ["lab:Giant"], []));
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
  });

  it("shows the server's message when re-planning fails", async () => {
    vi.spyOn(api, "setConstraints").mockRejectedValue(new ApiError("The run is busy.", 409));
    render(<UpgradeTimeline run={village} />);
    fireEvent.click(screen.getByRole("button", { name: "Veto lab:Giant" }));
    fireEvent.click(screen.getByRole("button", { name: /Re-plan with my pins/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("The run is busy."));
  });

  it("locks the controls while the run is still planning", () => {
    render(<UpgradeTimeline run={{ ...village, status: "running" }} />);
    expect(screen.getByRole("button", { name: "Pin lab:Giant" })).toBeDisabled();
  });
});
