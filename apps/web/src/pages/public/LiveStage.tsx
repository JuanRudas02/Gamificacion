import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { RotateCcw } from "lucide-react";
import { Celebration, CountUp, Jersey, Points, Sticker } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { sticker } from "./album";

const money = new Intl.NumberFormat("es-CO");
const HERO = "Valentina Ríos";

/** Datos de ejemplo (la pantalla lo dice), con los puntos que darían las reglas iniciales. */
const RIVALS = [
  { name: "Mateo Salgado", color: "#F4502A", points: 2480 },
  { name: "Camila Duarte", color: "#FFC21A", points: 1980 },
  { name: "Andrés Molina", color: "#12875A", points: 1710 },
];
const START = 1650;
const DEALS = [
  { title: "Grupo Nogal, renovación anual", amount: 18_400_000, points: 392 },
  { title: "Transportes Lindero, plan de flota", amount: 9_600_000, points: 348 },
  { title: "Constructora Albor, contrato marco", amount: 62_000_000, points: 610 },
];
/** `wonBy`: con qué cierre se gana; `null` si ya estaba pegada. */
const SLOTS: { number: number; wonBy: number | null }[] = [
  { number: 1, wonBy: null },
  { number: 7, wonBy: null },
  { number: 8, wonBy: 1 },
  { number: 9, wonBy: 3 },
  { number: 10, wonBy: 2 },
];

type Phase = "idle" | "ticket" | "score" | "sticker";
const spring = { type: "spring", stiffness: 320, damping: 26 } as const;

/** Un cierre de negocio que mueve el marcador y pega una lámina. El primero corre solo; los demás los dispara quien visita. */
export function LiveStage() {
  const reduced = useReducedMotion();
  const [deal, setDeal] = useState(0); // cierres ya recibidos
  const [phase, setPhase] = useState<Phase>("idle");
  const [party, setParty] = useState(false);
  const timers = useRef<number[]>([]);

  const clear = () => {
    timers.current.forEach(window.clearTimeout);
    timers.current = [];
  };
  const close = useCallback(
    (next: number) => {
      clear();
      setDeal(next);
      if (reduced) {
        setPhase("sticker");
        return;
      }
      setPhase("ticket");
      const at = (ms: number, run: () => void) => timers.current.push(window.setTimeout(run, ms));
      at(850, () => setPhase("score"));
      at(1900, () => setPhase("sticker"));
      if (next === DEALS.length) at(2700, () => setParty(true));
    },
    [reduced],
  );

  useEffect(() => {
    const first = window.setTimeout(() => close(1), 900);
    return () => {
      window.clearTimeout(first);
      clear();
    };
  }, [close]);

  const scored = phase === "score" || phase === "sticker" ? deal : Math.max(0, deal - 1);
  const pasted = phase === "sticker" ? deal : Math.max(0, deal - 1);
  const bonus = SLOTS.reduce((sum, { number, wonBy }) => sum + (wonBy !== null && wonBy <= pasted ? sticker(number).bonus_points : 0), 0);
  const points = START + bonus + DEALS.slice(0, scored).reduce((sum, d) => sum + d.points, 0);
  const rows = [...RIVALS, { name: HERO, color: "#9ADBCB", points }].sort((a, b) => b.points - a.points);
  const current = deal > 0 ? DEALS[deal - 1] : null;
  const busy = phase === "ticket" || phase === "score";
  const finished = deal === DEALS.length;

  return (
    <div className="relative">
      <div className="rounded-xl bg-arena p-4 pb-20 text-arena-foreground sm:p-6 sm:pb-28">
        <div className="mb-3 flex items-baseline justify-between gap-4">
          <p className="font-display text-xl font-bold leading-none sm:text-2xl">Ranking de la semana</p>
          <p className="shrink-0 text-sm text-arena-muted">Datos de ejemplo</p>
        </div>

        {/* El aviso del CRM */}
        <div className="relative h-[4.5rem]" aria-live="polite">
          <AnimatePresence mode="wait" initial={false}>
            {current ? (
              <motion.div
                key={deal}
                initial={reduced ? false : { y: -36, opacity: 0, rotate: -1.5 }}
                animate={{ y: 0, opacity: 1, rotate: 0 }}
                exit={reduced ? undefined : { opacity: 0, transition: { duration: 0.12 } }}
                transition={spring}
                className="flex h-full items-center gap-3 rounded-lg bg-white px-3.5 text-foreground sm:px-4"
              >
                <div className="min-w-0 flex-1 leading-tight">
                  <p className="text-sm font-semibold text-success">Negocio ganado<span className="hidden sm:inline"> en el CRM</span></p>
                  <p className="truncate font-semibold">{current.title}</p>
                </div>
                <p className="shrink-0 font-display text-[1.375rem] font-bold leading-none tabular-nums sm:text-3xl">$ {money.format(current.amount)}</p>
              </motion.div>
            ) : (
              <div className="grid h-full place-items-center rounded-lg border border-dashed border-arena-border text-sm text-arena-muted">Esperando el próximo cierre</div>
            )}
          </AnimatePresence>
        </div>

        <ol className="mt-3">
          {rows.map((row, index) => {
            const mine = row.name === HERO;
            return (
              <motion.li
                key={row.name}
                layout={reduced ? false : "position"}
                transition={spring}
                className={cn(
                  "relative flex h-[3.25rem] items-center gap-2.5 rounded-lg px-1.5 sm:h-14 sm:gap-3 sm:px-3",
                  mine ? "z-10 bg-arena-raised" : "border-b border-arena-border/60 last:border-0",
                )}
              >
                <span className={cn("w-6 text-center font-display text-3xl font-bold leading-none tabular-nums", index === 0 ? "text-mango" : "text-arena-muted")}>{index + 1}</span>
                <Jersey name={row.name} color={row.color} size={38} />
                <span className="min-w-0 flex-1 truncate font-semibold sm:text-lg">{row.name}</span>
                {mine && phase === "score" && current && (
                  <motion.span
                    initial={{ y: 14, opacity: 0, scale: 0.7 }}
                    animate={{ y: 0, opacity: 1, scale: 1 }}
                    transition={spring}
                    className="absolute right-20 rounded-[4px] bg-mango px-2 shadow sm:static sm:shadow-none py-0.5 font-display text-xl font-bold leading-tight text-mango-foreground"
                  >
                    +{current.points}
                  </motion.span>
                )}
                <Points value={row.points} className={cn("max-sm:[&>span:last-child]:hidden", index === 0 && "text-mango")} />
              </motion.li>
            );
          })}
        </ol>
      </div>

      {/* La página del álbum, encima del marcador */}
      <div className="relative -mt-16 ml-auto w-full rounded-xl bg-background p-3 text-foreground shadow-2xl shadow-arena/60 sm:-mt-24 sm:w-[94%] sm:translate-x-3 sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <p className="font-display text-xl font-bold leading-none sm:text-2xl">Álbum de Valentina</p>
          <p className="text-sm font-medium text-muted-foreground"><CountUp value={2 + pasted} /> de 5 láminas</p>
        </div>
        <ul className="grid grid-cols-5 gap-2 sm:gap-3">
          {SLOTS.map(({ number, wonBy }) => {
            const badge = sticker(number);
            const won = wonBy === null || pasted >= wonBy;
            return (
              <li key={number} className="relative">
                <Sticker badge={{ ...badge, earned_at: null, progress: 0 }} number={number} />
                {won && (
                  <motion.div
                    className="absolute inset-0 z-20"
                    initial={wonBy === null || reduced ? false : { y: -170, x: -30, scale: 2.1, rotate: -16, opacity: 0 }}
                    animate={{ y: 0, x: 0, scale: 1, rotate: 0, opacity: 1 }}
                    transition={{ type: "spring", stiffness: 210, damping: 20, opacity: { duration: 0.12 } }}
                  >
                    <Sticker badge={badge} number={number} />
                  </motion.div>
                )}
              </li>
            );
          })}
        </ul>
        <Button
          variant="outline"
          className="mt-4 w-full"
          disabled={busy}
          onClick={() => {
            if (!finished) return close(deal + 1);
            clear();
            setPhase("idle");
            setDeal(0);
          }}
        >
          {finished && !busy ? <><RotateCcw /> Empezar de nuevo</> : "Cerrar otro negocio"}
        </Button>
      </div>

      {party && (
        <Celebration title={`${HERO} completó la página`} subtitle="$ 62.000.000 con Constructora Albor. Negocio de ejemplo." onDone={() => setParty(false)}>
          <Sticker badge={sticker(9)} number={9} size="md" />
        </Celebration>
      )}
    </div>
  );
}
