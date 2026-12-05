import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent, RefObject } from "react";
import { clamp } from "@/lib/geometry";

const MIN_ZOOM = 1;
const MAX_ZOOM = 6;
const WHEEL_ZOOM = 1.15;
const BUTTON_ZOOM = 1.4;
const PAN_STEP = 40; // image pixels per arrow-key press

export interface MapView {
  k: number; // zoom factor
  x: number; // pan offset in image pixels
  y: number;
}

const HOME: MapView = { k: 1, x: 0, y: 0 };

/** Screen pixels per image pixel at zoom 1 (the map is letterboxed into its box), or 0 before it is laid out. */
export function useRenderedScale(svgRef: RefObject<SVGSVGElement | null>, w: number, h: number) {
  const [scale, setScale] = useState(0);
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const measure = () => {
      const r = el.getBoundingClientRect();
      setScale(r.width > 0 && r.height > 0 ? Math.min(r.width / w, r.height / h) : 0);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [svgRef, w, h]);
  return scale;
}

/** Zoom and pan for the blueprint map: mouse wheel, drag, arrow keys, + and -, and the zoom buttons.
 * The view never shows space outside the image. */
export function useMapView(svgRef: RefObject<SVGSVGElement | null>, w: number, h: number) {
  const [view, setView] = useState<MapView>(HOME);
  const drag = useRef<{ x: number; y: number } | null>(null);

  // client coordinates -> image pixels, accounting for how the SVG is letterboxed inside its box
  const toSvg = (clientX: number, clientY: number) => {
    const r = svgRef.current?.getBoundingClientRect();
    if (!r) return { px: 0, py: 0, s: 1 }; // not mounted: no event can reach here
    const s = Math.min(r.width / w, r.height / h);
    return {
      px: (clientX - r.left - (r.width - w * s) / 2) / s,
      py: (clientY - r.top - (r.height - h * s) / 2) / s,
      s,
    };
  };

  const zoomAt = (factor: number, px: number, py: number) =>
    setView((v) => {
      const k = clamp(v.k * factor, MIN_ZOOM, MAX_ZOOM);
      if (k === MIN_ZOOM) return HOME;
      const wx = (px - v.x) / v.k,
        wy = (py - v.y) / v.k;
      return { k, x: clamp(px - wx * k, w - w * k, 0), y: clamp(py - wy * k, h - h * k, 0) };
    });

  const pan = (dx: number, dy: number) =>
    setView((v) => ({
      ...v,
      x: clamp(v.x + dx, w - w * v.k, 0),
      y: clamp(v.y + dy, h - h * v.k, 0),
    }));

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const { px, py } = toSvg(e.clientX, e.clientY);
      zoomAt(e.deltaY < 0 ? WHEEL_ZOOM : 1 / WHEEL_ZOOM, px, py);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });

  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    drag.current = { x: e.clientX, y: e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    if (!drag.current) return;
    const { s } = toSvg(e.clientX, e.clientY);
    const dx = (e.clientX - drag.current.x) / s,
      dy = (e.clientY - drag.current.y) / s;
    drag.current = { x: e.clientX, y: e.clientY };
    pan(dx, dy);
  };
  const onPointerUp = () => {
    drag.current = null;
  };
  // Keyboard: arrow keys pan, + and - zoom (the zoom buttons do the same).
  const onKeyDown = (e: KeyboardEvent<SVGSVGElement>) => {
    const move: Record<string, [number, number] | undefined> = {
      ArrowLeft: [PAN_STEP, 0],
      ArrowRight: [-PAN_STEP, 0],
      ArrowUp: [0, PAN_STEP],
      ArrowDown: [0, -PAN_STEP],
    };
    const step = move[e.key];
    if (step) {
      e.preventDefault();
      pan(step[0], step[1]);
    } else if (e.key === "+" || e.key === "=") {
      e.preventDefault();
      zoomAt(BUTTON_ZOOM, w / 2, h / 2);
    } else if (e.key === "-") {
      e.preventDefault();
      zoomAt(1 / BUTTON_ZOOM, w / 2, h / 2);
    }
  };

  return {
    view,
    zoomIn: () => zoomAt(BUTTON_ZOOM, w / 2, h / 2),
    zoomOut: () => zoomAt(1 / BUTTON_ZOOM, w / 2, h / 2),
    reset: () => setView(HOME),
    handlers: {
      onPointerDown,
      onPointerMove,
      onPointerUp,
      onPointerCancel: onPointerUp,
      onKeyDown,
    },
  };
}
