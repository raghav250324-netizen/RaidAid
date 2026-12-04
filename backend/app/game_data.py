"""Static game facts. Never invent values: unknown stays None and is shown as "Unknown"."""

# Max allowed count of a building at a Town Hall level: {town_hall: {label: count}}.
# Left empty on purpose: coc.py's static data has no per-Town-Hall counts. Fill from the game
# data you trust; until then limits are "Unknown" and no count is flagged.
TOWN_HALL_LIMITS: dict[int, dict[str, int]] = {}


def max_count(label: str, town_hall: int) -> int | None:
    if label == "Town Hall":
        return 1  # a village only ever has one
    return TOWN_HALL_LIMITS.get(town_hall, {}).get(label)
