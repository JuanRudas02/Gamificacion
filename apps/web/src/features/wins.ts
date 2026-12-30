import type { Badge, Dashboard } from "@/lib/api";

/** Lo último que esta persona ya celebró en este dispositivo. */
export interface WinMark {
  level: number;
  badgeAt: number;
}
export type Win = { kind: "level"; number: number; name: string } | { kind: "badge"; badge: Badge };

const storageKey = (memberId: string) => `racha:celebrado:${memberId}`;

export function readMark(memberId: string): WinMark | null {
  try {
    const mark = JSON.parse(localStorage.getItem(storageKey(memberId)) ?? "null") as WinMark | null;
    return mark && Number.isFinite(mark.level) && Number.isFinite(mark.badgeAt) ? mark : null;
  } catch {
    return null;
  }
}

export function writeMark(memberId: string, mark: WinMark) {
  try {
    localStorage.setItem(storageKey(memberId), JSON.stringify(mark));
  } catch {
    // Navegación privada sin almacenamiento: a lo sumo se repite una celebración.
  }
}

/** La primera vez sólo se toma nota: no se celebra lo que ya estaba ganado. */
export function detectPersonalWins(mark: WinMark | null, dashboard: Pick<Dashboard, "level" | "recent_badges">) {
  const { level, recent_badges } = dashboard;
  const earnedAt = (badge: Badge) => (badge.earned_at ? Date.parse(badge.earned_at) : 0);
  const next: WinMark = { level: level.number, badgeAt: Math.max(mark?.badgeAt ?? 0, ...recent_badges.map(earnedAt)) };
  if (!mark) return { mark: next, wins: [] as Win[] };
  const wins: Win[] = recent_badges
    .filter((badge) => earnedAt(badge) > mark.badgeAt)
    .sort((a, b) => earnedAt(a) - earnedAt(b))
    .map((badge) => ({ kind: "badge", badge }));
  if (level.number > mark.level) wins.push({ kind: "level", number: level.number, name: level.name });
  return { mark: next, wins };
}
