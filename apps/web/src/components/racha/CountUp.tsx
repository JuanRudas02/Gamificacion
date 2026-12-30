import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";

const integer = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });

export interface CountUpProps {
  value: number;
  /** Milisegundos del recorrido. */
  duration?: number;
  format?: (value: number) => string;
  className?: string;
}

/** Cifra que corre desde el valor anterior hasta el nuevo. El primer render muestra el valor, sin contar desde cero. */
export function CountUp({ value, duration = 700, format = (n) => integer.format(n), className }: CountUpProps) {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState(value);
  const current = useRef(value);

  useEffect(() => {
    const from = current.current;
    if (from === value) return;
    if (reduced) {
      current.current = value;
      setShown(value);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / duration));
      const next = t === 1 ? value : Math.round(from + (value - from) * (1 - (1 - t) ** 3));
      current.current = next;
      setShown(next);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, duration, reduced]);

  return <span className={cn("tabular-nums", className)}>{format(shown)}</span>;
}
