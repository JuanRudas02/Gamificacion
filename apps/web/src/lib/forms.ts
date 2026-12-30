import { z } from "zod";

/** Lee números como se escriben en Colombia: "1.500.000", "$ 2.000", "0,5". Vacío → null; ilegible → NaN. */
export function parseNumber(text: string): number | null {
  const clean = text.replace(/[\s$]/g, "");
  if (!clean) return null;
  if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(clean)) return Number(clean.replace(/\./g, "").replace(",", "."));
  if (/^-?\d{1,3}(,\d{3}){2,}$/.test(clean)) return Number(clean.replace(/,/g, ""));
  return /^-?\d+([.,]\d+)?$/.test(clean) ? Number(clean.replace(",", ".")) : NaN;
}

/** Valor inicial de un campo numérico. */
export const numberText = (value: number | null | undefined) =>
  value === null || value === undefined ? "" : String(value).replace(".", ",");

interface Bounds {
  min?: number;
  max?: number;
  integer?: boolean;
}

function check(text: string, ctx: z.RefinementCtx, { min = 0, max = 1_000_000_000_000, integer = true }: Bounds) {
  const fail = (message: string) => {
    ctx.addIssue({ code: z.ZodIssueCode.custom, message });
    return z.NEVER;
  };
  const show = (value: number) => new Intl.NumberFormat("es-CO").format(value);
  const value = parseNumber(text);
  if (value === null) return null;
  if (Number.isNaN(value)) return fail("Escribe sólo números");
  if (integer && !Number.isInteger(value)) return fail("Escribe un número sin decimales");
  if (value < min) return fail(`Debe ser ${show(min)} o más`);
  if (value > max) return fail(`No puede pasar de ${show(max)}`);
  return value;
}

export const optionalNumber = (bounds: Bounds = {}) => z.string().transform((text, ctx) => check(text, ctx, bounds));
export const requiredNumber = (bounds: Bounds = {}) =>
  z.string().transform((text, ctx): number => {
    if (parseNumber(text) === null) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, message: "Escribe un número" });
      return z.NEVER;
    }
    return check(text, ctx, bounds) as number;
  });
export const requiredText = (message: string, max: number) =>
  z.string().trim().min(1, message).max(max, `Usa máximo ${max} caracteres`);
export const optionalText = (max: number) => z.string().trim().max(max, `Usa máximo ${max} caracteres`);
export const emailField = z.string().trim().toLowerCase().min(1, "Escribe el correo").email("Ese correo no parece válido");
