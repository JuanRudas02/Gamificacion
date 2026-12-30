import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Maximize, X } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import { useNavigate } from "react-router-dom";

import { Celebration, CountUp, Jersey, Logo, StreakFlame } from "@/components/racha";
import { detectWins, type Deal } from "@/features/arena";
import type { FeedItem, LeaderboardRow, TeamLeaderboardRow } from "@/lib/api";
import { useFormat } from "@/lib/format";
import { useCrmRefresh, useFeed, useLeaderboard, useTeamLeaderboard } from "@/lib/queries";
import { useMe } from "@/lib/session";

const FEED_LIMIT = 100;
const TOP = 7;
/** El petróleo de un equipo se perdería sobre el fondo de la Arena: la camiseta lleva borde claro. */
const OUTLINE = "[&>path:first-child]:stroke-white [&>path:first-child]:[stroke-opacity:0.6]";

/** Pantalla para el televisor de la sala: se lee de lejos y se actualiza sola. */
export default function Arena() {
  const { org } = useMe();
  const leaderboard = useLeaderboard("week", null, { live: true });
  const teams = useTeamLeaderboard("week", { live: true });
  const feed = useFeed(FEED_LIMIT, { live: true });
  useCrmRefresh();
  useWakeLock();

  const { deal, next } = useDealQueue(feed.isFetchedAfterMount ? feed.data : undefined);
  const { leave, enterFullscreen } = useArenaExit(deal !== undefined);

  const people = (leaderboard.data ?? []).filter((row) => row.xp > 0).slice(0, TOP);
  const offline = leaderboard.isError || feed.isError || leaderboard.failureCount > 0 || feed.failureCount > 0;

  return (
    <main className="flex min-h-dvh flex-col gap-[2.5vh] bg-arena p-4 text-arena-foreground sm:p-[2.5vw] lg:h-dvh lg:overflow-hidden">
      <header className="flex items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-[1.5vw]">
          <Logo className="shrink-0 text-2xl text-white [--logo-letter:#062D30] lg:text-[3.6vh]" />
          <h1 className="sr-only">Arena de {org.name}</h1>
          <p aria-hidden className="hidden min-w-0 truncate font-display text-[2.8vh] font-semibold text-arena-muted sm:block">{org.name}</p>
        </div>
        <div className="flex items-center gap-3">
          {offline && (
            <p role="status" className="text-base font-medium text-mango lg:text-[2.2vh]">
              Sin conexión, reintentando
            </p>
          )}
          <Clock />
          <ArenaButton label="Pantalla completa" onClick={enterFullscreen} className="hidden sm:grid">
            <Maximize className="size-5" />
          </ArenaButton>
          <ArenaButton label="Salir de la Arena (Esc)" onClick={leave}>
            <X className="size-6" />
          </ArenaButton>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] gap-[3vh] lg:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)] lg:gap-[3vw]">
        <section className="flex min-h-0 flex-col" aria-label="Ranking de la semana">
          <ArenaTitle>Marcador de la semana</ArenaTitle>
          {people.length ? (
            <Board rows={people} />
          ) : (
            <ArenaNote>
              {leaderboard.isPending
                ? "Cargando el marcador."
                : leaderboard.data
                  ? "Semana en ceros. La primera actividad abre el marcador."
                  : "No pudimos cargar el marcador. Seguimos intentando."}
            </ArenaNote>
          )}
        </section>
        <div className="flex min-h-0 flex-col gap-[3.5vh]">
          {!!teams.data?.length && <Teams rows={teams.data.slice(0, 4)} />}
          <Latest items={(feed.data ?? []).filter((item) => item.xp > 0).slice(0, 6)} />
        </div>
      </div>

      {deal && <DealCelebration key={deal.key} deal={deal} onDone={next} />}
    </main>
  );
}

function ArenaTitle({ children }: { children: ReactNode }) {
  return <h2 className="mb-[1.5vh] text-2xl font-semibold text-arena-muted lg:text-[3.2vh]">{children}</h2>;
}

function ArenaNote({ children }: { children: ReactNode }) {
  return <p className="max-w-[24ch] py-8 font-display text-4xl font-semibold lg:text-[6vh] lg:leading-tight">{children}</p>;
}

interface ArenaButtonProps {
  label: string;
  onClick: () => void;
  className?: string;
  children: ReactNode;
}

function ArenaButton({ label, onClick, className = "grid", children }: ArenaButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={`size-11 place-items-center rounded-md text-arena-muted hover:bg-arena-raised hover:text-arena-foreground focus-visible:ring-mango focus-visible:ring-offset-arena ${className}`}
    >
      {children}
    </button>
  );
}

function Clock() {
  const { date } = useFormat();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 5_000);
    return () => clearInterval(timer);
  }, []);
  return (
    <time className="whitespace-nowrap font-display text-2xl font-semibold tabular-nums lg:text-[3.6vh]">
      {date(now.toISOString(), { hour: "numeric", minute: "2-digit" })}
    </time>
  );
}

function Board({ rows }: { rows: LeaderboardRow[] }) {
  const reduced = useReducedMotion();
  return (
    <ol className="flex min-h-0 flex-1 flex-col gap-[1vh]">
      {rows.map((row, index) => {
        const first = index === 0;
        return (
          <motion.li
            key={row.player.id}
            layout={reduced ? false : "position"}
            transition={{ type: "spring", stiffness: 170, damping: 24 }}
            className={`flex min-h-16 items-center gap-3 rounded-lg px-4 sm:gap-[1.4vw] lg:min-h-0 lg:max-h-[13vh] lg:px-[1.4vw] ${
              first ? "bg-mango text-mango-foreground lg:flex-[1.35]" : "bg-arena-raised lg:flex-1"
            }`}
          >
            <span className="w-[1.2em] shrink-0 text-center font-display text-4xl font-bold leading-none tabular-nums lg:text-[6.4vh]">
              {row.rank}
            </span>
            <Jersey name={row.player.name} color={row.player.team_color} className={`h-10 w-auto lg:h-[7vh] ${OUTLINE}`} />
            <span className="min-w-0 flex-1 truncate font-display text-2xl font-semibold leading-[1.3] sm:text-3xl lg:text-[5vh] lg:leading-[1.3]">
              {row.player.name}
            </span>
            {row.streak_days > 1 && !first && (
              <span className="hidden shrink-0 xl:block">
                <StreakFlame days={row.streak_days} active size="md" />
              </span>
            )}
            <CountUp
              value={row.xp}
              className="shrink-0 font-display text-3xl font-bold leading-none sm:text-4xl lg:text-[6.4vh]"
            />
          </motion.li>
        );
      })}
    </ol>
  );
}

function Teams({ rows }: { rows: TeamLeaderboardRow[] }) {
  const { number } = useFormat();
  const reduced = useReducedMotion();
  const top = Math.max(1, ...rows.map((row) => row.xp));
  return (
    <section aria-label="Equipos">
      <ArenaTitle>Equipos</ArenaTitle>
      <ol className="space-y-[1.6vh]">
        {rows.map((row) => (
          <motion.li key={row.team.id} layout={reduced ? false : "position"}>
            <div className="flex items-baseline justify-between gap-3 font-display text-2xl font-semibold leading-tight lg:text-[3.8vh]">
              <span className="truncate">{row.team.name}</span>
              <span className="tabular-nums">{number(row.xp)}</span>
            </div>
            <div className="mt-[0.6vh] h-3 rounded-[4px] bg-arena-raised lg:h-[1.8vh]">
              <div
                className="h-full rounded-[4px] ring-1 ring-inset ring-white/35 transition-[width] duration-700"
                style={{ width: `${Math.max(2, (row.xp / top) * 100)}%`, backgroundColor: row.team.color }}
              />
            </div>
          </motion.li>
        ))}
      </ol>
    </section>
  );
}

function Latest({ items }: { items: FeedItem[] }) {
  const { money, relative, number } = useFormat();
  if (!items.length) return null;
  return (
    <section aria-label="Lo último" className="flex min-h-0 flex-1 flex-col overflow-hidden">
      <ArenaTitle>Lo último</ArenaTitle>
      <ul className="min-h-0 divide-y divide-arena-border overflow-hidden">
        {items.map((item) => (
          <li key={item.id} className="flex items-baseline justify-between gap-4 py-[1.1vh]">
            <div className="min-w-0">
              <p className="truncate text-lg font-semibold lg:text-[2.7vh] lg:leading-snug">{item.player.name}</p>
              <p className="truncate text-base text-arena-muted lg:text-[2.1vh] lg:leading-snug">
                {[item.title || item.reason, item.amount ? money(item.amount, true) : null, relative(item.occurred_at)]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
            <span className="shrink-0 font-display text-2xl font-bold tabular-nums text-mango lg:text-[3.6vh]">
              +{number(item.xp)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function DealCelebration({ deal, onDone }: { deal: Deal; onDone: () => void }) {
  const { money, number } = useFormat();
  return (
    <Celebration
      title={`${deal.player.name} cerró un negocio`}
      subtitle={`+${number(deal.xp)} puntos`}
      onDone={onDone}
    >
      <Jersey name={deal.player.name} color={deal.player.team_color} size={150} className={OUTLINE} />
      {!!deal.amount && (
        <p className="font-display text-[clamp(3rem,13vw,13rem)] font-bold leading-[0.85] tabular-nums text-white">
          {money(deal.amount)}
        </p>
      )}
      {deal.title && (
        <p className="text-balance font-display text-[clamp(1.75rem,4.5vw,5rem)] font-semibold leading-none">{deal.title}</p>
      )}
    </Celebration>
  );
}

/** Cola de negocios por celebrar, uno a la vez. Lo que ya estaba en el feed al abrir no se celebra. */
function useDealQueue(feed: FeedItem[] | undefined) {
  const seen = useRef<Set<string> | null>(null);
  const [queue, setQueue] = useState<Deal[]>([]);
  useEffect(() => {
    if (!feed) return;
    const result = detectWins(seen.current, feed);
    seen.current = result.seen;
    if (result.deals.length) setQueue((current) => [...current, ...result.deals]);
  }, [feed]);
  const next = useCallback(() => setQueue((current) => current.slice(1)), []);
  return { deal: queue[0] as Deal | undefined, next };
}

/** Esc cierra la celebración si hay una; si no, sale. En pantalla completa el navegador se queda con esa tecla. */
function useArenaExit(celebrating: boolean) {
  const navigate = useNavigate();
  const busy = useRef(celebrating);
  useEffect(() => {
    busy.current = celebrating;
  }, [celebrating]);

  const leave = useCallback(() => navigate("/app"), [navigate]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy.current) leave();
    };
    const onFullscreen = () => {
      if (!document.fullscreenElement) leave();
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("fullscreenchange", onFullscreen);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("fullscreenchange", onFullscreen);
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    };
  }, [leave]);

  const enterFullscreen = useCallback(() => {
    // iPhone no lo permite: la Arena ya ocupa toda la ventana, así que no hace falta avisar.
    void document.documentElement.requestFullscreen?.().catch(() => undefined);
  }, []);
  return { leave, enterFullscreen };
}

/** Evita que el televisor se apague mientras la Arena está a la vista. */
function useWakeLock() {
  useEffect(() => {
    let lock: WakeLockSentinel | undefined;
    let closed = false;
    const acquire = async () => {
      if (document.visibilityState !== "visible" || !("wakeLock" in navigator)) return;
      try {
        const next = await navigator.wakeLock.request("screen");
        if (closed) void next.release();
        else lock = next;
      } catch {
        // Sin permiso o con batería baja: la pantalla seguirá la configuración del equipo.
      }
    };
    void acquire();
    document.addEventListener("visibilitychange", acquire);
    return () => {
      closed = true;
      document.removeEventListener("visibilitychange", acquire);
      void lock?.release();
    };
  }, []);
}
