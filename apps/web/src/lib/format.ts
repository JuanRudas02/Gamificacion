import { useMemo } from "react";

import { useSession } from "./session";

const LOCALE = "es-CO";

/** Monedas donde un negocio se mide en millones y no en miles. */
const HIGH_DENOMINATION = new Set(["COP", "CLP", "ARS", "PYG", "CRC", "VES"]);

/** Unidad en la que la gente habla de ventas: "por cada millón" en pesos, "por cada mil" en dólares. */
export function amountUnit(currency: string): { size: number; label: string } {
  return HIGH_DENOMINATION.has(currency) ? { size: 1_000_000, label: "millón" } : { size: 1_000, label: "mil" };
}

export const formatNumber = (value: number, maximumFractionDigits = 0) =>
  new Intl.NumberFormat(LOCALE, { maximumFractionDigits }).format(value);

export function formatMoney(value: number, currency: string, compact = false): string {
  const text = new Intl.NumberFormat(LOCALE, {
    style: "currency",
    currency,
    currencyDisplay: "narrowSymbol",
    maximumFractionDigits: compact ? 1 : 0,
    minimumFractionDigits: 0,
    ...(compact ? { notation: "compact" as const, useGrouping: true } : {}),
  }).format(value);
  // La forma corta sale pegada ("$49 M") y la larga no ("$ 49.000.000"): se ven juntas, van iguales.
  return text.replace(/^([^\d\s-]+)(?=\d)/, "$1\u00a0");
}

/** Las fechas sin hora ("2026-03-01") son días del calendario: no se corren de zona horaria. */
function parse(iso: string, timeZone: string): { date: Date; timeZone: string } {
  return /^\d{4}-\d{2}-\d{2}$/.test(iso)
    ? { date: new Date(`${iso}T12:00:00Z`), timeZone: "UTC" }
    : { date: new Date(iso), timeZone };
}

export function formatDate(iso: string, timeZone: string, options?: Intl.DateTimeFormatOptions): string {
  const parsed = parse(iso, timeZone);
  return new Intl.DateTimeFormat(LOCALE, {
    ...(options ?? { day: "numeric", month: "short" }),
    timeZone: parsed.timeZone,
  }).format(parsed.date);
}

export function formatDateTime(iso: string, timeZone: string): string {
  return formatDate(iso, timeZone, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

export function formatRelative(iso: string, timeZone: string, now = Date.now()): string {
  const minutes = Math.round((now - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "ahora";
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.round(hours / 24);
  if (days === 1) return "ayer";
  if (days < 7) return `hace ${days} días`;
  return formatDate(iso, timeZone);
}

/** Día del calendario (AAAA-MM-DD) de un instante en una zona horaria. */
export function dayInZone(date: Date, timeZone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}

/** Instante ISO en que empieza (o termina) un día del calendario en una zona horaria. */
export function zonedDayBoundary(day: string, timeZone: string, edge: "start" | "end"): string {
  const wall = Date.parse(`${day}T${edge === "start" ? "00:00:00" : "23:59:59"}Z`);
  const offsetAt = (instant: number) => {
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat("en-US", {
        timeZone,
        hourCycle: "h23",
        year: "numeric",
        month: "numeric",
        day: "numeric",
        hour: "numeric",
        minute: "numeric",
        second: "numeric",
      })
        .formatToParts(new Date(instant))
        .map((part) => [part.type, Number(part.value)]),
    );
    return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second) - instant;
  };
  // Dos pasadas: la segunda corrige si el día cae en un cambio de horario.
  const guess = wall - offsetAt(wall);
  return new Date(wall - offsetAt(guess)).toISOString();
}

export const plural = (count: number, one: string, many: string) => `${formatNumber(count)} ${count === 1 ? one : many}`;

/** Formateadores con la moneda y la zona horaria de la organización en sesión. */
export function useFormat() {
  const { me } = useSession();
  const currency = me?.org.currency ?? "COP";
  const timeZone = me?.org.timezone ?? "America/Bogota";
  return useMemo(
    () => ({
      currency,
      timeZone,
      number: formatNumber,
      money: (value: number, compact = false) => formatMoney(value, currency, compact),
      date: (iso: string, options?: Intl.DateTimeFormatOptions) => formatDate(iso, timeZone, options),
      dateTime: (iso: string) => formatDateTime(iso, timeZone),
      relative: (iso: string) => formatRelative(iso, timeZone),
    }),
    [currency, timeZone],
  );
}
