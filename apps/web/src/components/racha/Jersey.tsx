import { cn } from "@/lib/utils";

const PETROL = "#0A4D52";
const INK = "#0B2B2E";

/** Texto oscuro o blanco: el que más contraste con el color del equipo. */
function inkOn(hex: string): string {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return "#fff";
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(match[1].slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.24 ? INK : "#fff";
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[1][0] : (parts[0] ?? "?").slice(0, 2);
  return letters.toUpperCase();
}

export interface JerseyProps {
  name: string;
  /** Color del equipo en hexadecimal; sin equipo, petróleo. */
  color?: string | null;
  /** Dorsal opcional (nivel, puesto). Reemplaza a las iniciales como cifra principal. */
  number?: number | string | null;
  /** Ancho en px. */
  size?: number;
  className?: string;
}

export function Jersey({ name, color, number, size = 40, className }: JerseyProps) {
  const fill = color || PETROL;
  const ink = inkOn(fill);
  const hasNumber = number !== undefined && number !== null && number !== "";
  const main = hasNumber ? String(number) : initials(name);
  const showName = hasNumber && size >= 56;
  const font = "'Barlow Condensed', sans-serif";

  return (
    <svg viewBox="0 0 64 60" width={size} height={(size * 60) / 64} role="img" aria-label={name} className={cn("shrink-0", className)}>
      <path
        d="M22 3 9 8a5 5 0 0 0-3 3L2 22l10 5 3-2v29a3 3 0 0 0 3 3h28a3 3 0 0 0 3-3V25l3 2 10-5-4-11a5 5 0 0 0-3-3L42 3c-2 5-18 5-20 0Z"
        fill={fill}
        stroke={INK}
        strokeOpacity="0.22"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      {/* Puños y cuello en un tono más oscuro del mismo equipo */}
      <path d="m3 19 10 5-1 3-10-5ZM61 19l-10 5 1 3 10-5ZM22 3c2 5 18 5 20 0l3 1c-3 9-23 9-26 0Z" fill={INK} fillOpacity="0.3" />
      {showName && (
        <text x="32" y="22" textAnchor="middle" fill={ink} fontSize="9" fontWeight="700" fontFamily={font}>
          {initials(name)}
        </text>
      )}
      <text x="32" y={showName ? 48 : 42} textAnchor="middle" fill={ink} fontSize={main.length > 2 ? 19 : showName ? 30 : 26} fontWeight="700" fontFamily={font}>
        {main}
      </text>
    </svg>
  );
}
