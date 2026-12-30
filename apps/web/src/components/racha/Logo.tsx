import { cn } from "@/lib/utils";

/** El cromo con la esquina despegándose. La carta usa `currentColor`; la letra, `--logo-letter`. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 48" aria-hidden="true" className={cn("h-8 w-auto", className)}>
      <path d="M7 1h19l13 13v27a6 6 0 0 1-6 6H7a6 6 0 0 1-6-6V7a6 6 0 0 1 6-6Z" fill="currentColor" />
      <path d="M26 1l13 13H29a3 3 0 0 1-3-3Z" className="fill-mango" />
      <path
        fillRule="evenodd"
        d="M10 40V18h10c5 0 8 2.6 8 7 0 3-1.5 5.2-4.2 6.3L28.5 40h-6.3l-3.9-8H16v8Zm6-13h3.5c1.6 0 2.5-.8 2.5-2.2s-.9-2.1-2.5-2.1H16Z"
        style={{ fill: "var(--logo-letter, #fff)" }}
      />
    </svg>
  );
}

/** Marca completa. Se escala con el tamaño de texto; sobre petróleo usa `text-white [--logo-letter:#0A4D52]`. */
export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-[0.35em] text-2xl text-primary", className)}>
      <LogoMark className="h-[1.3em]" />
      <span className="font-display text-[1.2em] font-bold leading-none">Racha</span>
    </span>
  );
}
