/**
 * The short roster code for one man's day, as the courier's sheet writes it.
 *
 * Ali, 2026-12-02: SD / SN = stand by day / night. The server stores the plain
 * shift ('day' / 'night') plus a separate standby yes/no, so a screen that reads
 * only the shift shows an SN man as a plain "N" — the bug Ali found 2027-01-01
 * (Hassan, 1-4 Jan). Every screen that shows a man's shift asks this function.
 *
 * Purple means standby everywhere, matching the web roster page and the day pills.
 */
export type RosterCode = 'D' | 'N' | 'SD' | 'SN' | 'Off' | 'L';

export function rosterCode(
  shift: string | null | undefined,
  standby = false,
): RosterCode | null {
  switch (shift) {
    case 'day':
      return standby ? 'SD' : 'D';
    case 'night':
      return standby ? 'SN' : 'N';
    case 'off':
      return 'Off';
    case 'leave':
      return 'L';
    default:
      return null;
  }
}

export const ROSTER_CODE_COLORS: Record<RosterCode, string> = {
  D: '#1976D2',
  N: '#1d2b53',
  SD: '#9254de',
  SN: '#391085',
  Off: '#757575',
  L: '#E53935',
};
