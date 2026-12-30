import type { Level } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { CountUp } from "./CountUp";

type Size = "sm" | "md" | "lg";
const integer = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });
const FONT = "'Barlow Condensed', sans-serif";

/* ---------- Puntos y monedas ---------- */

const POINTS = {
  sm: { value: "text-lg", unit: "text-xs", coin: "size-4", gap: "gap-1" },
  md: { value: "text-2xl", unit: "text-sm", coin: "size-5", gap: "gap-1.5" },
  lg: { value: "text-5xl", unit: "text-lg", coin: "size-9", gap: "gap-2" },
} as const;

export function CoinIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={cn("size-5 shrink-0", className)}>
      <circle cx="12" cy="13" r="10.5" fill="#C98E00" />
      <circle cx="12" cy="11" r="10.5" className="fill-mango" />
      <circle cx="12" cy="11" r="7.7" fill="none" stroke="#B57F00" strokeWidth="1.3" />
      <path d="M12 6.4l1.4 2.9 3.2.4-2.3 2.2.6 3.1-2.9-1.5L9.1 15l.6-3.1-2.3-2.2 3.2-.4Z" fill="#0B2B2E" />
    </svg>
  );
}

export interface PointsProps {
  value: number;
  kind?: "xp" | "coins";
  size?: Size;
  /** Antepone "+" a los valores positivos (para movimientos). */
  signed?: boolean;
  className?: string;
}

/** Hereda el color del texto: sirve igual sobre blanco y en la Arena. */
export function Points({ value, kind = "xp", size = "md", signed = false, className }: PointsProps) {
  const s = POINTS[size];
  return (
    <span className={cn("inline-flex items-baseline whitespace-nowrap", s.gap, className)}>
      {kind === "coins" && <CoinIcon className={cn(s.coin, "self-center")} />}
      <CountUp
        value={value}
        className={cn("font-display font-bold leading-none", s.value)}
        format={(n) => (signed && n > 0 ? "+" : "") + integer.format(n)}
      />
      {kind === "xp" ? <span className={cn("font-medium opacity-80", s.unit)}>pts</span> : <span className="sr-only">monedas</span>}
    </span>
  );
}

/* ---------- Racha ---------- */

const FLAME = { sm: 22, md: 48, lg: 96 } as const;

export interface StreakFlameProps {
  days: number;
  /** ¿Ya hubo actividad hoy? Si no, la llama queda en contorno: la racha está en juego. */
  active: boolean;
  size?: Size;
  className?: string;
}

export function StreakFlame({ days, active, size = "md", className }: StreakFlameProps) {
  const px = FLAME[size];
  const inside = size !== "sm";
  const label = `Racha de ${days} ${days === 1 ? "día" : "días"}${active ? "" : ", sin actividad hoy"}`;
  return (
    <span role="img" aria-label={label} className={cn("inline-flex items-center gap-1", className)}>
      <svg viewBox="0 0 48 58" width={(px * 48) / 58} height={px} aria-hidden="true">
        <path
          d="M26 2c1 10 17 16 17 34 0 12-8 20-19 20S5 48 5 37c0-8 4-13 9-19 0 4 2 7 4 8 0-9 2-18 8-24Z"
          fill={active ? "hsl(var(--coral))" : "#fff"}
          stroke="hsl(var(--coral))"
          strokeWidth={active ? 0 : size === "sm" ? 5 : 3}
          strokeDasharray={active || size === "sm" ? undefined : "5 4"}
          strokeLinejoin="round"
        />
        {active && <path d="M24 23c1 7 12 10 12 20 0 7-5 11-12 11s-12-4-12-11c0-9 10-12 12-20Z" className="fill-mango" />}
        {inside && (
          <text x="24" y="49" textAnchor="middle" fontSize={days > 99 ? 14 : 19} fontWeight="700" fontFamily={FONT} fill="#0B2B2E">
            {days}
          </text>
        )}
      </svg>
      {!inside && <span className="font-display text-lg font-bold leading-none tabular-nums">{days}</span>}
    </span>
  );
}

/* ---------- Avance ---------- */

const TONE = { primary: "bg-primary", mango: "bg-mango", coral: "bg-coral", success: "bg-success" } as const;

export interface ProgressTrackProps {
  /** Entre 0 y 1. */
  value: number;
  tone?: keyof typeof TONE;
  label?: string;
  className?: string;
}

export function ProgressTrack({ value, tone = "primary", label = "Avance", className }: ProgressTrackProps) {
  const pct = Math.round(Math.min(1, Math.max(0, Number.isFinite(value) ? value : 0)) * 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
      className={cn("track-cuts h-2.5 w-full overflow-hidden rounded-[3px] bg-foreground/10", className)}
    >
      <div
        className={cn("h-full w-full origin-left transition-transform duration-700 ease-out", TONE[tone])}
        style={{ transform: `scaleX(${pct / 100})` }}
      />
    </div>
  );
}

/* ---------- Nivel ---------- */

export function LevelBar({ level, xp, className }: { level: Level; xp: number; className?: string }) {
  const missing = level.next_xp === null ? null : Math.max(0, level.next_xp - xp);
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <svg viewBox="0 0 48 54" className="h-14 w-auto shrink-0" role="img" aria-label={`Nivel ${level.number}`}>
        <path d="M4 3h40v32c0 3-1 5-4 7L24 52 8 42c-3-2-4-4-4-7Z" className="fill-primary" />
        <path d="M4 3h40v7H4Z" className="fill-mango" />
        <text x="24" y="37" textAnchor="middle" fontSize="27" fontWeight="700" fontFamily={FONT} fill="#fff">
          {level.number}
        </text>
      </svg>
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3">
          <span className="font-display text-xl font-bold leading-tight">{level.name}</span>
          <span className="text-sm tabular-nums text-muted-foreground">
            {missing === null ? "Nivel máximo" : `Faltan ${integer.format(missing)} pts para el nivel ${level.number + 1}`}
          </span>
        </div>
        <ProgressTrack value={level.next_xp === null ? 1 : level.progress} tone="mango" label={`Avance del nivel ${level.number}`} />
      </div>
    </div>
  );
}
