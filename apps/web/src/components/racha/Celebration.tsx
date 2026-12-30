import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { motion, useReducedMotion } from "framer-motion";

const COLORS = ["#FFC21A", "#F4502A", "#0A4D52", "#FFFFFF", "#9ADBCB"];
const DURATION = 4200;
const GRAVITY = 900;

/** Papelitos y laminitas que saltan de los lados y caen, como en la tribuna. */
function throwPaper(canvas: HTMLCanvasElement): () => void {
  const ctx = canvas.getContext("2d");
  if (!ctx) return () => undefined;
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  const W = window.innerWidth;
  const H = window.innerHeight;
  canvas.width = W * ratio;
  canvas.height = H * ratio;
  ctx.scale(ratio, ratio);

  const reach = Math.sqrt(2 * GRAVITY * H); // impulso para rozar el borde superior
  const pieces = Array.from({ length: Math.round(Math.min(150, 60 + W / 12)) }, (_, i) => {
    const left = i % 2 === 0;
    const card = i % 7 === 0;
    return {
      x: left ? -10 : W + 10,
      y: H * (0.75 + Math.random() * 0.25),
      vx: (left ? 1 : -1) * W * (0.1 + Math.random() * 0.55),
      vy: -reach * (0.55 + Math.random() * 0.45),
      w: card ? 22 : 7 + Math.random() * 5,
      h: card ? 31 : 11 + Math.random() * 8,
      angle: Math.random() * 6.28,
      spin: (Math.random() - 0.5) * 7,
      flip: Math.random() * 6.28,
      flipSpeed: 4 + Math.random() * 7,
      color: COLORS[i % COLORS.length],
      card,
    };
  });

  let frame = 0;
  let last = performance.now();
  const draw = (now: number) => {
    const dt = Math.min(0.04, Math.max(0, now - last) / 1000);
    last = now;
    ctx.clearRect(0, 0, W, H);
    let alive = false;
    for (const p of pieces) {
      p.vy = Math.min(p.vy + GRAVITY * dt, 260); // el papel cae despacio
      p.vx *= 1 - 0.9 * dt;
      p.x += p.vx * dt + Math.sin(p.flip) * 0.8;
      p.y += p.vy * dt;
      p.angle += p.spin * dt;
      p.flip += p.flipSpeed * dt;
      if (p.y < H + 40) alive = true;
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.angle);
      ctx.scale(Math.cos(p.flip), 1);
      ctx.fillStyle = p.card ? "#fff" : p.color;
      ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
      if (p.card) {
        ctx.fillStyle = p.color === "#FFFFFF" ? "#0A4D52" : p.color;
        ctx.fillRect(-p.w / 2 + 2, -p.h / 2 + 2, p.w - 4, p.h - 10);
      }
      ctx.restore();
    }
    if (alive) frame = requestAnimationFrame(draw);
  };
  frame = requestAnimationFrame(draw);
  return () => cancelAnimationFrame(frame);
}

export interface CelebrationProps {
  title: string;
  subtitle?: string;
  onDone: () => void;
  /** Algo que mostrar sobre el título: una lámina, una camiseta. */
  children?: ReactNode;
}

/** Se cierra sola, con un clic o con Escape. Con movimiento reducido no hay papelitos ni desplazamientos. */
export function Celebration({ title, subtitle, onDone, children }: CelebrationProps) {
  const reduced = useReducedMotion();
  const canvas = useRef<HTMLCanvasElement>(null);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);

  useEffect(() => {
    const stop = !reduced && canvas.current ? throwPaper(canvas.current) : undefined;
    const timer = window.setTimeout(() => done.current(), DURATION);
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") done.current();
    };
    window.addEventListener("keydown", key);
    return () => {
      stop?.();
      window.clearTimeout(timer);
      window.removeEventListener("keydown", key);
    };
  }, [reduced]);

  return createPortal(
    <motion.div
      className="fixed inset-0 z-[80] grid cursor-pointer place-items-center overflow-hidden bg-arena/95 p-6 text-arena-foreground"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.18 }}
      onClick={() => done.current()}
    >
      <motion.div
        role="status"
        className="relative flex max-w-4xl flex-col items-center gap-6 text-center"
        initial={reduced ? false : { scale: 0.82, y: 30 }}
        animate={{ scale: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 260, damping: 18 }}
      >
        {children}
        <div>
          <p className="text-balance font-display text-5xl font-bold leading-[0.95] text-mango sm:text-7xl">{title}</p>
          {subtitle && <p className="mt-4 text-balance text-xl font-medium sm:text-2xl">{subtitle}</p>}
        </div>
      </motion.div>
      <canvas ref={canvas} aria-hidden="true" className="pointer-events-none absolute inset-0 size-full" />
    </motion.div>,
    document.body,
  );
}
