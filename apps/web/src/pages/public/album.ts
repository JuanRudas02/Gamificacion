import type { StickerBadge } from "@/components/racha";
import type { Metric, Rarity } from "@/lib/api/types";

/** Las 12 láminas con que empieza toda cuenta (apps/server/game/defaults.py), con un avance inventado para mostrarlas. */
const sample = (name: string, icon: string, rarity: Rarity, metric: Metric, bonus_points: number, progress = 1): StickerBadge => ({
  name, icon, rarity, metric, bonus_points, progress, earned_at: progress >= 1 ? "2026-01-01T00:00:00Z" : null,
});

export const SAMPLE_ALBUM: StickerBadge[] = [
  sample("Primer contacto", "phone", "common", "event_count", 20),
  sample("Voz de acero", "phone-call", "rare", "event_count", 150),
  sample("Agenda llena", "calendar-check", "common", "event_count", 80),
  sample("Cara a cara", "handshake", "rare", "event_count", 200, 0.6),
  sample("Buen olfato", "search", "common", "event_count", 80, 0.8),
  sample("Sobre la mesa", "file-text", "common", "event_count", 100),
  sample("Primer gol", "trophy", "common", "event_count", 100),
  sample("Goleador", "target", "rare", "event_count", 300),
  sample("Club de los 500", "gem", "legendary", "event_amount", 1000),
  sample("En ritmo", "flame", "common", "streak", 50),
  sample("Imparable", "zap", "legendary", "streak", 500),
  sample("Diez mil", "star", "rare", "xp", 250, 0.4),
];

/** La lámina por su número en el álbum. */
export const sticker = (number: number) => SAMPLE_ALBUM[number - 1];
