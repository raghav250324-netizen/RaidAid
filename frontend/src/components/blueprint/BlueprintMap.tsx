import { useId, useMemo } from "react";
import type { RefObject } from "react";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AttackScript, Overlays, ScoutItem } from "@/lib/types";
import { BoxesLayer, MapDefs, RangesLayer, SpotsLayer, TrapsLayer } from "./BaseLayers";
import { MapText } from "./MapText";
import { makeFrame } from "./mapFrame";
import { EntryLayer, HeroesLayer, SpellsLayer } from "./ScriptLayers";
import { useMapView, useRenderedScale } from "./useMapView";

export interface Layers {
  entry: boolean;
  spells: boolean;
  heroes: boolean;
  traps: boolean;
  ranges: boolean;
  spots: boolean;
  boxes: boolean;
}

export interface Highlight {
  ref: string | null;
  boxIds: string[];
}

interface Props {
  imageUrl: string;
  script: AttackScript;
  items: ScoutItem[];
  overlays: Overlays | null;
  layers: Layers;
  time: number | null; // seconds revealed so far; null = everything
  highlight: Highlight;
  svgRef: RefObject<SVGSVGElement | null>;
  /** List the plan steps in the hidden text version of the map (leave off where the steps are already listed on the page). */
  stepsAsText?: boolean;
}

/** The screenshot with the attack script drawn on it, layer by layer. Zoom and pan with the mouse, the keyboard or the buttons. */
export function BlueprintMap({
  imageUrl,
  script,
  items,
  overlays,
  layers,
  time,
  highlight,
  svgRef,
  stepsAsText = false,
}: Props) {
  const textId = useId();
  const [w, h] = script.image_size;
  const byId = useMemo(() => new Map(items.map((i) => [i.id, i])), [items]);
  const screenScale = useRenderedScale(svgRef, w, h);
  const f = makeFrame(script.image_size, byId, time, highlight.ref, screenScale);
  const { view, zoomIn, zoomOut, reset, handlers } = useMapView(svgRef, w, h);

  return (
    <div className="relative h-full w-full overflow-hidden rounded-xl border border-border bg-surface">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${w} ${h}`}
        className="h-full w-full cursor-grab touch-none select-none active:cursor-grabbing"
        tabIndex={0}
        aria-describedby={textId}
        role="img"
        aria-label="Attack blueprint: the enemy base screenshot with the attack script drawn on it. Scroll or press plus and minus to zoom, drag or use the arrow keys to pan. The same information is listed as text below."
        {...handlers}
      >
        <MapDefs f={f} />
        <g data-zoom-group transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          <image href={imageUrl} x={0} y={0} width={w} height={h} preserveAspectRatio="none" />
          {layers.boxes && <BoxesLayer f={f} items={items} boxIds={highlight.boxIds} />}
          {layers.ranges && <RangesLayer overlays={overlays} />}
          {layers.spots && <SpotsLayer overlays={overlays} />}
          {layers.traps && <TrapsLayer f={f} zones={script.trap_zones} />}
          {layers.heroes && <HeroesLayer f={f} script={script} />}
          {layers.spells && <SpellsLayer f={f} script={script} />}
          {layers.entry && <EntryLayer f={f} script={script} />}
        </g>
      </svg>
      <MapText id={textId} items={items} script={script} stepsAsText={stepsAsText} />
      <div className="absolute right-2 top-2 flex flex-col gap-1">
        <Button size="icon-sm" variant="secondary" aria-label="Zoom in" onClick={zoomIn}>
          <ZoomIn />
        </Button>
        <Button size="icon-sm" variant="secondary" aria-label="Zoom out" onClick={zoomOut}>
          <ZoomOut />
        </Button>
        <Button size="icon-sm" variant="secondary" aria-label="Reset view" onClick={reset}>
          <Maximize2 />
        </Button>
      </div>
    </div>
  );
}
