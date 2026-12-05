// Keeping the Scout Review in step with the server: edits are saved as a draft, then the server-computed
// layers (and, for Roast My Base, the vulnerability score) are fetched again for the saved boxes.
import { useEffect, useMemo, useState } from "react";
import type { Dispatch, SetStateAction } from "react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { itemsSignature } from "@/lib/geometry";
import type { Overlays, ScoutItem, ScoutMap, Vulnerability } from "@/lib/types";

const SAVE_DELAY_MS = 400;

export const message = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

/** Saves the edited boxes as a draft after a short pause. The server recounts the sides and re-checks the
 * entry zones; their new values are merged into the map. `pending` is true while an edit is not yet counted. */
export function useDraftSync(
  map: ScoutMap | null,
  active: boolean,
  items: ScoutItem[],
  setItems: Dispatch<SetStateAction<ScoutItem[]>>,
  setMap: Dispatch<SetStateAction<ScoutMap | null>>,
) {
  const [syncedSig, setSyncedSig] = useState(""); // the edit the server has counted
  const sig = useMemo(() => itemsSignature(items), [items]);
  const mapId = map?.id;

  useEffect(() => {
    if (!mapId || !active || sig === syncedSig) return;
    const sent = items;
    const save = async () => {
      try {
        const saved = await api.saveDraft(mapId, sent);
        setMap((m) =>
          m
            ? {
                ...m,
                side_counts: saved.side_counts,
                weak_points: saved.weak_points,
                flags: saved.flags,
              }
            : m,
        );
        setItems((current) => {
          if (itemsSignature(current) !== itemsSignature(sent)) return current; // edited again meanwhile: wait for the next save
          const sides = new Map(saved.items.map((i) => [i.id, i.side]));
          return current.map((i) => ({ ...i, side: sides.get(i.id) ?? i.side }));
        });
        setSyncedSig(itemsSignature(sent));
      } catch (e) {
        toast.error(message(e));
        setSyncedSig(itemsSignature(sent)); // do not retry in a loop; the next edit tries again
      }
    };
    const timer = setTimeout(() => void save(), SAVE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [items, mapId, active, sig, syncedSig, setItems, setMap]);

  return { sig, syncedSig, setSyncedSig, pending: map !== null && sig !== syncedSig };
}

/** Fetches a server-computed view of the saved boxes when `ready`, again whenever `refreshKey` changes.
 * Answers that arrive after the inputs changed again are dropped. */
function useServerView<T>(
  load: ((scoutId: string) => Promise<T>) | null,
  mapId: string | undefined,
  ready: boolean,
  refreshKey: string,
) {
  const [value, setValue] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (!load || !mapId || !ready) return;
    let current = true;
    setLoading(true);
    load(mapId)
      .then((v) => current && setValue(v))
      .catch((e: unknown) => current && toast.error(message(e)))
      .finally(() => current && setLoading(false));
    return () => {
      current = false;
    };
  }, [load, mapId, ready, refreshKey]);
  return { value, setValue, loading };
}

/** Range rings, spell spots and threats for the saved boxes (they depend on the boxes, so wait for the save).
 * Fetched again after every save and whenever a layer is switched. */
export function useScoutOverlays(mapId: string | undefined, ready: boolean, refreshKey: string) {
  const v = useServerView<Overlays>(api.overlays, mapId, ready, refreshKey);
  return { overlays: v.value, setOverlays: v.setValue, overlaysLoading: v.loading };
}

/** Roast My Base: the Base Vulnerability Score follows every edit once it is saved. */
export function useVulnerability(
  roast: boolean,
  mapId: string | undefined,
  ready: boolean,
  refreshKey: string,
) {
  const v = useServerView<Vulnerability>(
    roast ? api.vulnerability : null,
    mapId,
    ready,
    refreshKey,
  );
  return { vuln: v.value, setVuln: v.setValue, vulnLoading: v.loading };
}
