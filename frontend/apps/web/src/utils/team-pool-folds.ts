/**
 * Team pool groups that fold (Ali, 2026-12-02): "the name card is wide so i
 * have to scroll too much to find a name". Each group (Spec Mech, Insp Elec…)
 * opens and closes with a click; the browser remembers which were open.
 *
 * Rules:
 *  - Nothing saved yet -> only the first group on screen is open.
 *  - While a search or day filter is on, every group still shown is open:
 *    a match must never hide inside a closed drawer.
 */
export const OPEN_GROUPS_KEY = 'wp.teamPool.openGroups';

type Store = Pick<Storage, 'getItem' | 'setItem'> | null | undefined;

/** The saved list, or null when nothing (or something broken) is saved. */
export function loadOpenGroups(store: Store): string[] | null {
  try {
    const raw = store?.getItem(OPEN_GROUPS_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw);
    return Array.isArray(value) ? value.filter((v) => typeof v === 'string') : null;
  } catch {
    return null;
  }
}

export function saveOpenGroups(store: Store, keys: string[]): void {
  try {
    store?.setItem(OPEN_GROUPS_KEY, JSON.stringify(keys));
  } catch {
    // Private mode or a full disk: folding still works, it is just not remembered.
  }
}

export function isGroupOpen(
  key: string,
  saved: string[] | null,
  firstVisibleKey: string | undefined,
  filtering: boolean,
): boolean {
  if (filtering) return true;
  if (saved === null) return key === firstVisibleKey;
  return saved.includes(key);
}

/** The list after one click on `key`, starting from what is on screen now. */
export function toggleGroup(key: string, openNow: string[]): string[] {
  return openNow.includes(key) ? openNow.filter((k) => k !== key) : [...openNow, key];
}

/** How many of these men work at least one night (N or SN) on the plan days. */
export function nightCount(
  userIds: number[],
  planDates: string[],
  shiftsByUser: Record<number, { shifts?: Record<string, string> } | undefined>,
): number {
  return userIds.filter((id) => {
    const shifts = shiftsByUser[id]?.shifts || {};
    return planDates.some((d) => shifts[d] === 'night');
  }).length;
}
