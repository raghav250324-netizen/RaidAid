import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import type { Run } from "@/lib/types";
import { runInView, ScriptCoordinates } from "./ScriptCoordinates";
import { script } from "@/test/fixtures";

describe("Judge view: attack script coordinates", () => {
  it("knows which run is on screen", () => {
    expect(runInView("/blueprint/r1")).toBe("r1");
    expect(runInView("/war-room/abc")).toBe("abc");
    expect(runInView("/scout")).toBeNull();
  });

  it("lists every step with its exact points, while the player-facing text has none", async () => {
    const withCoords = {
      ...script,
      timeline: script.timeline.map((s) => ({
        ...s,
        text: "Deploy 10 Giants on the bottom edge.",
        coords: "(100, 900)",
      })),
    };
    vi.spyOn(api, "run").mockResolvedValue({ script: withCoords } as unknown as Run & {
      plans: [];
    });
    render(<ScriptCoordinates runId="r1" />);
    const list = await screen.findByRole("list", { name: "Attack script coordinates" });
    expect(list).toHaveTextContent("Deploy 10 Giants on the bottom edge. (100, 900)");
  });

  it("says so when the run has no script", async () => {
    vi.spyOn(api, "run").mockResolvedValue({ script: null } as unknown as Run & { plans: [] });
    render(<ScriptCoordinates runId="r1" />);
    expect(await screen.findByText("This run has no attack script yet.")).toBeInTheDocument();
  });
});
