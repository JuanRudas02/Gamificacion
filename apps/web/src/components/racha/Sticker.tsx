import { useRef, type CSSProperties, type PointerEvent } from "react";
import type { Badge, Metric, Rarity } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { Icon } from "./Icon";
import { ProgressTrack } from "./Meters";

export type StickerBadge = Pick<Badge, "name" | "icon" | "rarity" | "metric" | "bonus_points" | "earned_at" | "progress">;

export interface StickerProps {
  badge: StickerBadge;
  /** "fluid" (por defecto) ocupa el ancho de su celda; en una rejilla es lo que quieres. */
  size?: "sm" | "md" | "lg" | "fluid";
  /** Número de la lámina en el álbum. */
  number?: number;
  onClick?: () => void;
  className?: string;
}

export const rarityLabel: Record<Rarity, string> = { common: "Común", rare: "Rara", legendary: "Legendaria" };

const WIDTH = { sm: "4.5rem", md: "9.5rem", lg: "17rem", fluid: "100%" } as const;

const MATERIAL: Record<Rarity, { base: string; print: string; number: string; bonus: CSSProperties; icon: string }> = {
  common: { base: "#0A4D52", print: "#146068", number: "#fff", bonus: { background: "#fff", color: "#0B2B2E" }, icon: "#9ADBCB" },
  rare: { base: "#FFC21A", print: "#F0A800", number: "#0B2B2E", bonus: { background: "#0B2B2E", color: "#FFC21A" }, icon: "#F4502A" },
  legendary: { base: "#FFE9B0", print: "#FFFFFF", number: "#0B2B2E", bonus: { background: "#0B2B2E", color: "#fff" }, icon: "#FFC21A" },
};

/** El fondo impreso cuenta de qué trata la lámina: puntos, volumen, dinero o constancia. */
function Ground({ metric, print, base, opacity = 1 }: { metric: Metric; print: string; base?: string; opacity?: number }) {
  return (
    <svg className="sticker__ground" viewBox="0 0 100 112" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {base && <rect width="100" height="112" fill={base} />}
      <g opacity={opacity} fill={print}>
        {metric === "xp" &&
          Array.from({ length: 12 }, (_, i) => <path key={i} d="M50 66 38 -70 62 -70Z" transform={`rotate(${i * 30} 50 66)`} />)}
        {metric === "event_count" &&
          [92, 74, 56, 38].map((r) => <circle key={r} cx="50" cy="66" r={r} fill="none" stroke={print} strokeWidth="9" />)}
        {metric === "event_amount" && [0, 1, 2, 3, 4].map((i) => <rect key={i} x={i * 21} y={92 - i * 19} width="14" height="130" />)}
        {metric === "streak" && [0, 1, 2, 3, 4].map((i) => <path key={i} d={`M-10 ${22 + i * 27}l60-30 60 30v13l-60-30-60 30Z`} />)}
      </g>
    </svg>
  );
}

export function Sticker({ badge, size = "fluid", number, onClick, className }: StickerProps) {
  const root = useRef<HTMLElement | null>(null);
  const earned = badge.earned_at !== null;
  const legendary = badge.rarity === "legendary";
  const m = MATERIAL[badge.rarity];
  const pct = Math.round(Math.min(1, Math.max(0, badge.progress)) * 100);

  const move = (event: PointerEvent<HTMLElement>) => {
    const el = root.current;
    if (!el || !earned) return;
    const box = el.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width;
    const y = (event.clientY - box.top) / box.height;
    el.dataset.live = "true";
    el.style.setProperty("--px", `${(x * 100).toFixed(1)}%`);
    el.style.setProperty("--py", `${(y * 100).toFixed(1)}%`);
    if (event.pointerType === "mouse" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const tilt = legendary ? 20 : 9;
      el.style.setProperty("--ry", `${((x - 0.5) * tilt).toFixed(2)}deg`);
      el.style.setProperty("--rx", `${((0.5 - y) * tilt).toFixed(2)}deg`);
    }
  };
  const leave = () => {
    const el = root.current;
    if (!el) return;
    delete el.dataset.live;
    for (const name of ["--px", "--py", "--rx", "--ry"]) el.style.removeProperty(name);
  };

  const numberStyle = earned ? { color: m.number } : undefined;
  const face = (
    <span className={earned ? "sticker__card" : "sticker__slot"}>
      <span className="sticker__art">
        {earned && legendary && <span className="sticker__holo" />}
        {earned && <Ground metric={badge.metric} base={legendary ? undefined : m.base} print={m.print} opacity={legendary ? 0.4 : 1} />}
        {earned && badge.rarity === "rare" && <span className="sticker__foil" />}
        {earned && legendary && <span className="sticker__glare" />}
        {number !== undefined && <span aria-hidden className="sticker__number" style={numberStyle}>{number}</span>}
        {earned && badge.bonus_points > 0 && <span aria-hidden className="sticker__bonus" style={m.bonus}>+{badge.bonus_points.toLocaleString("es-CO")}</span>}
        <span className="sticker__icon">
          {earned ? (
            <>
              <Icon name={badge.icon} stroke="#fff" fill="#fff" strokeWidth={5} style={{ filter: "drop-shadow(0 1.5cqw 1.5cqw rgb(11 43 46 / 0.35))" }} />
              <Icon name={badge.icon} stroke="#0B2B2E" fill={m.icon} strokeWidth={1.6} />
            </>
          ) : (
            <Icon name={badge.icon} stroke="hsl(173 13% 73%)" fill="hsl(173 13% 73%)" strokeWidth={3} />
          )}
        </span>
        {!earned && pct > 0 && (
          <span className="absolute inset-x-[5cqw] bottom-[5cqw] z-[3] block">
            <ProgressTrack value={badge.progress} className="h-[4.5cqw] min-h-1 bg-white/80" label={`Avance de ${badge.name}`} />
          </span>
        )}
      </span>
      <span className="sticker__caption">
        <span className="sticker__name">{badge.name}</span>
      </span>
    </span>
  );

  const shared = {
    ref: (el: HTMLElement | null) => {
      root.current = el;
    },
    "aria-label": `${badge.name}, lámina ${rarityLabel[badge.rarity].toLowerCase()}${earned ? ", en tu álbum" : `, sin conseguir, ${pct} % de avance`}`,
    style: { width: WIDTH[size] },
    onPointerMove: move,
    onPointerLeave: leave,
    onPointerCancel: leave,
  };
  return onClick ? (
    <button type="button" onClick={onClick} {...shared} className={cn("sticker shrink-0 rounded-lg", className)}>
      {face}
    </button>
  ) : (
    <div role="img" {...shared} className={cn("sticker shrink-0", className)}>
      {face}
    </div>
  );
}
