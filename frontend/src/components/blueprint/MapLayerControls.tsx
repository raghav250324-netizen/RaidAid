import { Toggle } from "@/components/ui/toggle";
import type { Layers } from "./BlueprintMap";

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

/** One toggle button per map layer. */
export function MapLayerControls({
  layers,
  onChange,
}: {
  layers: Layers;
  onChange: (layers: Layers) => void;
}) {
  return (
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
  );
}
