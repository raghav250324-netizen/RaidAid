# Design tokens

There were no design images in `design/` when the Attack Blueprint was built, so the tokens come from `CLAUDE.md`.
The single source in code is `frontend/src/styles/tokens.css`. Components use the variables (Tailwind names such as `text-warning`,
`bg-surface`, or `var(--warning)` in SVG), never raw hex values.

| Group | Tokens | Meaning |
|---|---|---|
| Surfaces | `--bg #0B0D12`, `--surface #12151C`, `--raised #1A1E28`, `--border #262B38` | Page, cards, popovers, 1px lines |
| Text | `--text #E8EAF0`, `--text-muted #8B93A7` | Body and secondary text |
| Action | `--action #6C7BFF` (called "accent" in CLAUDE.md) | The one primary action on a screen |
| Status | `--success #3DD68C`, `--warning #F5B544`, `--danger #FF5C6C` | State only |
| Agents | `--agent-scout #3CC6C9`, `--agent-strategist #A99BFF`, `--agent-optimizer #7BD88F`, `--agent-critic #FF8A6B` | Always with the agent's name or icon |
| Map layers | `--map-entry`, `--map-spell`, `--map-hero`, `--map-ground`, `--map-air`, `--map-trap` | A kind of element on the Attack Blueprint |
| Shape | card 12px, control 8px | |
| Spacing | 8, 16, 24, 32, 48 px | 8px grid |
| Type | 12 / 14 / 16 / 20 / 28 px | Inter (UI), JetBrains Mono (numbers, times, coordinates), Oxanium (page titles only) |
| Motion | 180ms ease-out | 0ms when the user prefers reduced motion |

The map-layer colours (`--map-*`) are the only values not listed in `CLAUDE.md`; they exist so layers can be told apart.
