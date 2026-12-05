import type { AttackScript, ScoutItem } from "@/lib/types";

const clock = (second: number) =>
  `${Math.floor(second / 60)}:${String(Math.floor(second % 60)).padStart(2, "0")}`;

/** The map as text, for screen readers (the SVG points here with aria-describedby). */
export function MapText({
  id,
  items,
  script,
  stepsAsText,
}: {
  id: string;
  items: ScoutItem[];
  script: AttackScript;
  stepsAsText: boolean;
}) {
  return (
    <div className="sr-only" role="group" aria-label="The map as text" id={id}>
      <p>{items.length} defenses on the map. Levels are only shown when the player typed them.</p>
      <ul aria-label="Defenses">
        {items.map((i) => (
          <li key={i.id}>
            {i.label}, level {i.level ?? "Unknown"}
            {i.side ? `, on the ${i.side} o clock side` : ""}
          </li>
        ))}
      </ul>
      {stepsAsText && (
        <ol aria-label="Plan steps">
          {script.timeline.map((s, n) => (
            <li key={n}>
              At {clock(s.second)}: {s.text}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
