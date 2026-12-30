import type { FeedItem } from "@/lib/api";

/** Un negocio que se importa con más de tres días no es noticia: suma, pero no interrumpe la sala. */
const FRESH_MS = 3 * 24 * 60 * 60 * 1000;
/** Tras una importación grande se celebran sólo los últimos, para no tapar el marcador. */
const MAX_BATCH = 5;

export interface Deal {
  key: string;
  player: FeedItem["player"];
  title: string;
  amount: number | null;
  xp: number;
}

/** Varias reglas pueden premiar el mismo negocio: se celebra una vez, con los puntos sumados. */
const dealKey = (item: FeedItem) => [item.player.id, item.occurred_at, item.title ?? "", item.amount ?? ""].join("|");

export const isDealWon = (item: FeedItem) => item.kind === "rule" && item.event_type === "deal.won";

/**
 * Compara el feed con lo ya visto. `seen` nulo = primera lectura: todo se da por visto y nada se celebra.
 * Se comparan ids y no fechas, porque el reloj del televisor puede estar corrido.
 */
export function detectWins(
  seen: ReadonlySet<string> | null,
  feed: FeedItem[],
  now = Date.now(),
): { seen: Set<string>; deals: Deal[] } {
  const next = new Set(seen ?? []);
  const deals = new Map<string, Deal>();
  // El feed llega del más nuevo al más viejo; se celebra en el orden en que pasó.
  for (const item of [...feed].reverse()) {
    if (next.has(item.id)) continue;
    next.add(item.id);
    if (!seen || !isDealWon(item) || now - Date.parse(item.occurred_at) > FRESH_MS) continue;
    const key = dealKey(item);
    const existing = deals.get(key);
    if (existing) existing.xp += item.xp;
    else deals.set(key, { key, player: item.player, title: item.title ?? "", amount: item.amount, xp: item.xp });
  }
  return { seen: next, deals: [...deals.values()].slice(-MAX_BATCH) };
}
