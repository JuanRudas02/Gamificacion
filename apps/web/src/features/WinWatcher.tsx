import { useEffect, useState } from "react";

import { Celebration, Sticker } from "@/components/racha";
import { useDashboard } from "@/lib/queries";
import { useMe } from "@/lib/session";
import { detectPersonalWins, readMark, writeMark, type Win } from "./wins";

/** Celebra una lámina nueva o un cambio de nivel, esté donde esté la persona dentro de la app. */
export function WinWatcher() {
  const { member } = useMe();
  const { data } = useDashboard();
  const [queue, setQueue] = useState<Win[]>([]);

  useEffect(() => {
    if (!data) return;
    const { mark, wins } = detectPersonalWins(readMark(member.id), data);
    writeMark(member.id, mark);
    if (wins.length) setQueue((current) => [...current, ...wins]);
  }, [data, member.id]);

  const win = queue[0];
  if (!win) return null;
  const done = () => setQueue((current) => current.slice(1));
  return win.kind === "level" ? (
    <Celebration
      key={`level-${win.number}`}
      title={`Subiste a ${win.name}`}
      subtitle={`Ya estás en el nivel ${win.number}.`}
      onDone={done}
    />
  ) : (
    <Celebration
      key={win.badge.id}
      title={win.badge.name}
      subtitle={
        win.badge.bonus_points
          ? `Lámina nueva para tu álbum. Suma ${win.badge.bonus_points} puntos.`
          : "Lámina nueva para tu álbum."
      }
      onDone={done}
    >
      <Sticker badge={win.badge} size="lg" />
    </Celebration>
  );
}
