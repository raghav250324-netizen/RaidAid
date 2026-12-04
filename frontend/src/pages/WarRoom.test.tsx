import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import WarRoom from "./WarRoom";
import { api, ApiError } from "@/lib/api";
import { run, usage } from "@/test/fixtures";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

function open(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/war-room" element={<WarRoom />} />
        <Route path="/war-room/:runId" element={<WarRoom />} />
      </Routes>
    </MemoryRouter>,
  );
}

const withPlans = (r = run()) => ({ ...r, plans: [] });

beforeEach(() => {
  vi.spyOn(api, "usage").mockResolvedValue(usage());
  vi.spyOn(api, "events").mockResolvedValue([]);
  vi.spyOn(api, "scout").mockRejectedValue(new ApiError("none", 404));
  vi.spyOn(api, "overlays").mockRejectedValue(new ApiError("none", 404));
});

describe("War Room states", () => {
  it("shows an empty state with a next step when there is no run", () => {
    open("/war-room");
    expect(screen.getByRole("heading", { level: 1, name: "War Room" })).toBeInTheDocument();
    expect(screen.getByText("No run to show")).toBeInTheDocument();
    expect(screen.getByText("Scan an enemy base").closest("a")).toHaveAttribute("href", "/scout");
  });

  it("shows a friendly error, not a stack trace, when the run cannot be loaded", async () => {
    vi.spyOn(api, "run").mockRejectedValue(new ApiError("Cannot reach the server.", 0));
    open("/war-room/r1");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Cannot reach the server.");
    expect(alert).toHaveTextContent("Check that the backend is running");
  });

  it("shows the budget-cap banner with a link to Rules when a run was stopped by a cap", async () => {
    vi.spyOn(api, "run").mockResolvedValue(
      withPlans(
        run({
          status: "failed",
          budget_stop: { kind: "calls_run", message: "This run used its 8 model calls." },
        }),
      ),
    );
    open("/war-room/r1");
    const banner = await screen.findByText("Stopped by a budget cap.");
    expect(banner.closest("[role=alert]")).toHaveTextContent("This run used its 8 model calls.");
    expect(screen.getByText("Open Rules").closest("a")).toHaveAttribute("href", "/rules");
  });

  it("has no budget banner on a normal run", async () => {
    vi.spyOn(api, "run").mockResolvedValue(withPlans());
    open("/war-room/r1");
    await waitFor(() => expect(api.run).toHaveBeenCalled());
    await screen.findByText(/Debate/);
    expect(screen.queryByText("Stopped by a budget cap.")).not.toBeInTheDocument();
  });

  it("labels recorded model responses as Replay", async () => {
    vi.spyOn(api, "run").mockResolvedValue(withPlans(run({ replayed: true })));
    open("/war-room/r1");
    expect(await screen.findByText("Replay: recorded model responses")).toBeInTheDocument();
  });
});
