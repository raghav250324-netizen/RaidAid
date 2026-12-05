import { useState } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DEFAULT_LAYERS, MapLayerControls } from "./MapLayerControls";
import { MapLegend } from "@/components/MapLegend";
import type { Layers } from "./BlueprintMap";

function Controls() {
  const [layers, setLayers] = useState<Layers>(DEFAULT_LAYERS);
  return <MapLayerControls layers={layers} onChange={setLayers} />;
}

describe("map layer toggles and legend", () => {
  it("every layer toggle says whether it is on", () => {
    render(<Controls />);
    const group = screen.getByRole("group", { name: "Map layers" });
    const toggles = within(group).getAllByRole("button");
    expect(toggles).toHaveLength(7);
    for (const t of toggles) expect(t).toHaveAttribute("aria-pressed");
    expect(within(group).getByRole("button", { name: "Ranges" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(within(group).getByRole("button", { name: "Traps" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("the legend explains the layers that are on, and follows the toggles", () => {
    render(<Controls />);
    const legend = () => screen.getByRole("list", { name: "Map legend" });
    expect(legend()).toHaveTextContent("Hero path");
    expect(legend()).not.toHaveTextContent("Air range");
    fireEvent.click(screen.getByRole("button", { name: "Ranges" }));
    expect(screen.getByRole("button", { name: "Ranges" })).toHaveAttribute("aria-pressed", "true");
    expect(legend()).toHaveTextContent("Ground range");
    expect(legend()).toHaveTextContent("Air range");
  });

  it("draws each swatch in the layer's colour and line style", () => {
    render(
      <MapLegend
        label="Test legend"
        entries={[
          { label: "Solid", colour: "var(--map-ground)", shape: "circle" },
          { label: "Dotted", colour: "var(--map-air)", shape: "circle", dash: "2 3" },
        ]}
      />,
    );
    const [solid, dotted] = screen.getAllByRole("listitem").map((li) => li.querySelector("circle"));
    expect(solid).toHaveAttribute("stroke", "var(--map-ground)");
    expect(solid).not.toHaveAttribute("stroke-dasharray");
    expect(dotted).toHaveAttribute("stroke-dasharray", "2 3");
  });

  it("renders nothing without entries", () => {
    const { container } = render(<MapLegend label="Empty" entries={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
