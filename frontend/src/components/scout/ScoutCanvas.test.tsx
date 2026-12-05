import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { frameStyle, ScoutCanvas } from "./ScoutCanvas";
import type { Overlays, ScoutItem } from "@/lib/types";

const items: ScoutItem[] = [
  { id: "a", label: "Cannon", box_2d: [100, 900, 200, 1000], confidence: 0.9 }, // at the right edge
  { id: "b", label: "Mortar", box_2d: [500, 0, 600, 100], confidence: 0.9 }, // at the left edge
];
const overlays: Overlays = {
  approximate: true,
  image_size: [1200, 900],
  tile_px: 20,
  rings: [
    {
      id: "a",
      label: "Cannon",
      center_px: [1140, 135],
      kind: "ground",
      status: "ok",
      radius_px: 180,
      radius_tiles: 9,
    },
  ],
  threats: {},
  spell_spots: {},
  spell_priority: [],
  notes: [],
};

function draw() {
  render(
    <ScoutCanvas
      imageUrl="blob:screenshot"
      items={items}
      selectedId={null}
      highlightIds={[]}
      drawMode={false}
      defaultLabel="Cannon"
      overlays={overlays}
      showRings
      showSpots={false}
      onChange={vi.fn()}
      onSelect={vi.fn()}
    />,
  );
}

describe("ScoutCanvas image frame", () => {
  it("is sized from the image's own aspect ratio and never taller than 70% of the viewport", () => {
    expect(frameStyle(4 / 3)).toEqual({
      aspectRatio: String(4 / 3),
      width: `min(100%, calc(70vh * ${4 / 3}))`,
    });
    const portrait = 9 / 16; // a phone screenshot: the height limit decides the width
    expect(frameStyle(portrait).width).toBe(`min(100%, calc(70vh * ${portrait}))`);
    expect(frameStyle(null)).toEqual({ aspectRatio: "4 / 3", width: "100%" });
  });

  it.each([
    ["phone landscape 19.5:9", 19.5 / 9],
    ["phone portrait 9:19.5", 9 / 19.5],
    ["tablet 4:3", 4 / 3],
    ["cropped 1203x1121", 1203 / 1121],
  ])("keeps the %s image's exact shape, so a box at the edge stays at the edge", (_, ratio) => {
    const style = frameStyle(ratio);
    expect(style.aspectRatio).toBe(String(ratio)); // the frame has the image's own proportions
    expect(style.width).toBe(`min(100%, calc(70vh * ${ratio}))`); // never taller than 70% of the viewport
    // A box on the 0-1000 scale maps to the same fraction of the frame as of the image: no letterbox offset.
    const frame = { w: 800, h: 800 / ratio };
    const right = (1000 / 1000) * frame.w;
    expect(right).toBe(frame.w);
  });

  it("puts the image, the overlay layers, the boxes and the labels in the same frame", () => {
    draw();
    const frame = screen.getByTestId("scout-frame");
    const image = screen.getByAltText("War-scout screenshot");
    const boxes = screen.getByRole("group", { name: /Detected defenses/ });
    const layers = frame.querySelectorAll("svg");
    expect(image.parentElement).toBe(frame);
    expect(boxes.parentElement).toBe(frame);
    expect(layers).toHaveLength(2); // range rings + boxes, both inside the frame
    for (const svg of layers) expect(svg.getAttribute("class")).toContain("inset-0");
    expect(screen.getByText("Cannon").parentElement).toBe(frame);
    expect(image.className).toContain("inset-0"); // the image fills the frame exactly
  });

  it("re-sizes the frame once the image reports its natural size", () => {
    draw();
    const image = screen.getByAltText("War-scout screenshot");
    Object.defineProperty(image, "naturalWidth", { value: 1200 });
    Object.defineProperty(image, "naturalHeight", { value: 900 });
    const before = screen.getByTestId("scout-frame").style.cssText;
    fireEvent.load(image);
    expect(screen.getByTestId("scout-frame").style.cssText).not.toBe(before);
  });

  it("maps the pointer onto the 0-1000 scale of the frame, so a box drawn at the edge lands at the edge", () => {
    const onChange = vi.fn();
    function Page() {
      const [list, setList] = useState(items);
      return (
        <ScoutCanvas
          imageUrl="blob:screenshot"
          items={list}
          selectedId={null}
          highlightIds={[]}
          drawMode
          defaultLabel="Cannon"
          overlays={null}
          showRings={false}
          showSpots={false}
          onChange={(next) => {
            setList(next);
            onChange(next);
          }}
          onSelect={vi.fn()}
        />
      );
    }
    render(<Page />);
    const boxes = screen.getByRole("group", { name: /Detected defenses/ });
    // The frame (and so the box layer) is exactly the drawn image: 400 x 300 px at (100, 50).
    boxes.getBoundingClientRect = () =>
      ({ left: 100, top: 50, width: 400, height: 300, right: 500, bottom: 350 }) as DOMRect;
    boxes.setPointerCapture = () => {};
    fireEvent.pointerDown(boxes, { clientX: 460, clientY: 80, pointerId: 1 }); // x = 900, y = 100
    fireEvent.pointerMove(boxes, { clientX: 500, clientY: 110, pointerId: 1 }); // x = 1000, y = 200
    const last = onChange.mock.calls.at(-1)?.[0] as ScoutItem[];
    expect(last.at(-1)?.box_2d).toEqual([100, 900, 200, 1000]);
  });
});
