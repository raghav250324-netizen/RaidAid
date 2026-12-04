import { createRef } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AttackBlueprint from "./AttackBlueprint";
import { BlueprintMap, type Layers } from "@/components/blueprint/BlueprintMap";
import { api, ApiError } from "@/lib/api";
import { items, run, script } from "@/test/fixtures";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

function open(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/blueprint" element={<AttackBlueprint />} />
        <Route path="/blueprint/:runId" element={<AttackBlueprint />} />
      </Routes>
    </MemoryRouter>,
  );
}

const ready = () =>
  run({ status: "approved", scout_id: "s1", script, script_status: "approved", round: 1 });

beforeEach(() => {
  vi.spyOn(api, "scout").mockRejectedValue(new ApiError("none", 404));
  vi.spyOn(api, "overlays").mockRejectedValue(new ApiError("none", 404));
});

describe("Blueprint layer toggles", () => {
  it("offers one pressed/unpressed toggle per map layer and flips it on click", async () => {
    vi.spyOn(api, "run").mockResolvedValue({ ...ready(), plans: [] });
    open("/blueprint/r1");
    const group = await screen.findByRole("group", { name: "Map layers" });
    const names = ["Entry", "Spells", "Heroes", "Traps", "Ranges", "Spell spots", "Defenses"];
    for (const n of names) {
      expect(group.querySelector(`button[aria-pressed]`)).not.toBeNull();
      expect(screen.getByRole("button", { name: n })).toHaveAttribute("aria-pressed");
    }
    // Defenses starts on, Ranges starts off (the page's own defaults)
    const defenses = screen.getByRole("button", { name: "Defenses" });
    const ranges = screen.getByRole("button", { name: "Ranges" });
    expect(defenses).toHaveAttribute("aria-pressed", "true");
    expect(ranges).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(defenses);
    fireEvent.click(ranges);
    expect(defenses).toHaveAttribute("aria-pressed", "false");
    expect(ranges).toHaveAttribute("aria-pressed", "true");
  });

  it("shows a friendly error when the run cannot be loaded", async () => {
    vi.spyOn(api, "run").mockRejectedValue(new ApiError("Cannot reach the server.", 0));
    open("/blueprint/r1");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Cannot reach the server.");
  });

  it("explains an unapproved plan instead of drawing a blueprint", async () => {
    vi.spyOn(api, "run").mockResolvedValue({ ...run({ status: "running" }), plans: [] });
    open("/blueprint/r1");
    expect(await screen.findByText("The council is still planning")).toBeInTheDocument();
    expect(screen.getByText("Open the War Room").closest("a")).toHaveAttribute(
      "href",
      "/war-room/r1",
    );
  });

  it("shows an empty state with no run id", () => {
    open("/blueprint");
    expect(screen.getByText("Scan an enemy base").closest("a")).toHaveAttribute("href", "/scout");
  });
});

describe("BlueprintMap layers", () => {
  const all: Layers = {
    entry: true,
    spells: true,
    heroes: true,
    traps: true,
    ranges: true,
    spots: true,
    boxes: true,
  };
  const draw = (layers: Layers) =>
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
      />,
    );

  it("draws a box per defense when the Defenses layer is on and none when it is off", () => {
    const on = draw(all);
    const withBoxes = on.container.querySelectorAll("rect").length;
    on.unmount();
    const off = draw({ ...all, boxes: false });
    const without = off.container.querySelectorAll("rect").length;
    expect(withBoxes - without).toBe(items.length);
  });

  it("has a text label for the map as a whole", () => {
    const { container } = draw(all);
    expect(container.querySelector("svg")).toHaveAttribute("role", "img");
    expect(container.querySelector("svg")).toHaveAttribute("aria-label");
  });
});
