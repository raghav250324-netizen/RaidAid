import { createRef } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AttackBlueprint from "@/pages/AttackBlueprint";
import { BlueprintMap, type Layers } from "@/components/blueprint/BlueprintMap";
import { UpgradeTimeline } from "@/components/village/UpgradeTimeline";
import { api, ApiError } from "@/lib/api";
import { items, run, script } from "./fixtures";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const layers: Layers = {
  entry: true,
  spells: true,
  heroes: true,
  traps: true,
  ranges: false,
  spots: false,
  boxes: true,
};

function blueprintAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/blueprint" element={<AttackBlueprint />} />
        <Route path="/blueprint/:runId" element={<AttackBlueprint />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.spyOn(api, "scout").mockRejectedValue(new ApiError("none", 404));
  vi.spyOn(api, "overlays").mockRejectedValue(new ApiError("none", 404));
});

describe("one h1 on every state of the Attack Blueprint page", () => {
  it("with no run", () => {
    blueprintAt("/blueprint");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("when the run cannot be loaded", async () => {
    vi.spyOn(api, "run").mockRejectedValue(new ApiError("Cannot reach the server.", 0));
    blueprintAt("/blueprint/r1");
    await screen.findByRole("alert");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("while the plan is not approved", async () => {
    vi.spyOn(api, "run").mockResolvedValue({ ...run({ status: "running" }), plans: [] });
    blueprintAt("/blueprint/r1");
    await screen.findByText("The council is still planning");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("with the finished blueprint", async () => {
    vi.spyOn(api, "run").mockResolvedValue({
      ...run({ status: "approved", scout_id: "s1", script, script_status: "approved" }),
      plans: [],
    });
    blueprintAt("/blueprint/r1");
    await screen.findByRole("group", { name: "Map layers" });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });
});

describe("the map has a text alternative and works from the keyboard", () => {
  const draw = (stepsAsText: boolean) =>
    render(
      <BlueprintMap
        imageUrl="/x.png"
        script={script}
        items={items}
        overlays={null}
        layers={layers}
        time={null}
        highlight={{ ref: null, boxIds: [] }}
        svgRef={createRef<SVGSVGElement>()}
        stepsAsText={stepsAsText}
      />,
    );

  it("lists every defense as text, with Unknown for a level nobody typed", () => {
    draw(false);
    const list = screen.getByRole("list", { name: "Defenses" });
    expect(list.children).toHaveLength(items.length);
    expect(list).toHaveTextContent("Air Defense, level Unknown");
    expect(screen.queryByRole("list", { name: "Plan steps" })).not.toBeInTheDocument();
  });

  it("can also list the plan steps", () => {
    draw(true);
    expect(screen.getByRole("list", { name: "Plan steps" })).toHaveTextContent(
      "At 0:05: Deploy 10 Giant",
    );
  });

  it("is focusable, described by the text version, and zooms with + and -", () => {
    const { container } = draw(false);
    const svg = container.querySelector("svg")!;
    expect(svg).toHaveAttribute("tabindex", "0");
    const described = svg.getAttribute("aria-describedby")!;
    expect(document.getElementById(described)).toHaveAttribute("aria-label", "The map as text");
    const group = container.querySelector("[data-zoom-group]")!;
    expect(group.getAttribute("transform")).toContain("scale(1)");
    fireEvent.keyDown(svg, { key: "+" });
    expect(group.getAttribute("transform")).toContain("scale(1.4)");
    fireEvent.keyDown(svg, { key: "-" });
    expect(group.getAttribute("transform")).toContain("scale(1)");
  });
});

describe("timeline bars are reachable and described", () => {
  it("each upgrade bar is focusable and carries its full text", () => {
    render(
      <UpgradeTimeline
        run={run({
          kind: "village",
          status: "approved",
          schedule: {
            now: "2030-01-01T00:00:00Z",
            horizon_end: "2030-01-02T00:00:00Z",
            war_windows: [],
            lanes: [
              {
                id: "l1",
                kind: "lab",
                name: "Laboratory",
                jobs: [
                  {
                    key: "lab:Giant",
                    item: "Giant",
                    from_level: 8,
                    to_level: 9,
                    start: "2030-01-01T00:00:00Z",
                    end: "2030-01-01T10:00:00Z",
                    hours: 10,
                    cost: { resource: "Elixir", amount: 1200000 },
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
        })}
      />,
    );
    const bar = screen.getByRole("img", { name: /^Giant 8 to 9:/ });
    expect(bar).toHaveAttribute("tabindex", "0");
    expect(bar).toHaveAccessibleName(/Elixir/);
  });
});
