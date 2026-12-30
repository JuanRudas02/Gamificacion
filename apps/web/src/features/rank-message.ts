import type { Dashboard } from "@/lib/api";
import { plural } from "@/lib/format";

export function rankMessage(
  data: Pick<Dashboard, "rank_week" | "xp_week" | "xp_to_next_rank" | "player_count">,
): string {
  if (!data.rank_week || !data.xp_week) return "Tu próxima actividad te mete en la tabla de esta semana.";
  if (data.rank_week === 1) return data.player_count > 1 ? "Vas de primero. Defiende el puesto." : "Vas de primero.";
  if (!data.xp_to_next_rank) return `Estás a un paso del puesto ${data.rank_week - 1}.`;
  const verb = data.xp_to_next_rank === 1 ? "Te falta" : "Te faltan";
  return `${verb} ${plural(data.xp_to_next_rank, "punto", "puntos")} para alcanzar el puesto ${data.rank_week - 1}.`;
}
