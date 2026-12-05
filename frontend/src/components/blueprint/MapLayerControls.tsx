import { MapLegend } from "@/components/MapLegend";
import type { LegendEntry } from "@/components/MapLegend";
import { Toggle } from "@/components/ui/toggle";
import type { Layers } from "./BlueprintMap";

/** What each layer draws, in the same colours and line styles as the map (see BaseLayers and ScriptLayers). */
const LEGEND: Record<keyof Layers, LegendEntry[]> = {
  entry: [
    { label: "Wave: arrow to its first target", colour: "var(--map-entry)", shape: "line" },
    { label: "Funnel zone", colour: "var(--map-entry)", shape: "area", dash: "2 4" },
  ],
  spells: [
    { label: "Spell, true radius", colour: "var(--map-spell)", shape: "circle" },
    { label: "Spell, radius unknown", colour: "var(--map-spell)", shape: "circle", dash: "3 2" },
  ],
  heroes: [{ label: "Hero path", colour: "var(--map-hero)", shape: "line", dash: "6 3" }],
  traps: [
    { label: "Likely trap zone (estimate)", colour: "var(--map-trap)", shape: "area", dash: "4 3" },
  ],
  ranges: [
    { label: "Ground range", colour: "var(--map-ground)", shape: "circle" },
    { label: "Air range", colour: "var(--map-air)", shape: "circle", dash: "2 3" },
  ],
  spots: [
    { label: "Lightning spot", colour: "var(--map-spell)", shape: "circle" },
    { label: "Earthquake spot", colour: "var(--map-spell)", shape: "circle", dash: "5 3" },
  ],
  boxes: [{ label: "Defense box", colour: "var(--agent-scout)", shape: "box" }],
};

const LAYER_LABELS: [keyof Layers, string][] = [
  ["entry", "Entry"],
  ["spells", "Spells"],
  ["heroes", "Heroes"],
  ["traps", "Traps"],
  ["ranges", "Ranges"],
  ["spots", "Spell spots"],
  ["boxes", "Defenses"],
];

export const DEFAULT_LAYERS: Layers = {
  entry: true,
  spells: true,
  heroes: true,
  traps: true,
  ranges: false,
  spots: false,
  boxes: true,
};

/** One toggle button per map layer, and a legend for the layers that are on. */
export function MapLayerControls({
  layers,
  onChange,
}: {
  layers: Layers;
  onChange: (layers: Layers) => void;
}) {
  return (
    <div className="space-y-2">
      <div role="group" aria-label="Map layers" className="flex flex-wrap gap-1">
        {LAYER_LABELS.map(([key, label]) => (
          <Toggle
            key={key}
            size="sm"
            variant="outline"
            pressed={layers[key]}
            aria-pressed={layers[key]}
            onPressedChange={(v) => onChange({ ...layers, [key]: v })}
          >
            {label}
          </Toggle>
        ))}
      </div>
      <MapLegend
        label="Map legend"
        entries={LAYER_LABELS.filter(([key]) => layers[key]).flatMap(([key]) => LEGEND[key])}
      />
    </div>
  );
}
