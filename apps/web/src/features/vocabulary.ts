/** Traduce los campos del motor a frases que un gerente comercial lee sin ayuda. */
import type { Metric, Rarity, Role, Rule } from "@/lib/api";
import { amountUnit, formatMoney, formatNumber, plural } from "@/lib/format";

interface EventTypeInfo {
  type: string;
  label: string;
  one: string;
  many: string;
  hasAmount: boolean;
}

export const EVENT_TYPES: EventTypeInfo[] = [
  { type: "deal.won", label: "Negocio ganado", one: "negocio ganado", many: "negocios ganados", hasAmount: true },
  { type: "proposal.sent", label: "Propuesta enviada", one: "propuesta enviada", many: "propuestas enviadas", hasAmount: true },
  { type: "meeting.held", label: "Reunión realizada", one: "reunión realizada", many: "reuniones realizadas", hasAmount: false },
  { type: "meeting.booked", label: "Reunión agendada", one: "reunión agendada", many: "reuniones agendadas", hasAmount: false },
  { type: "call.logged", label: "Llamada registrada", one: "llamada", many: "llamadas", hasAmount: false },
  { type: "email.sent", label: "Correo enviado", one: "correo enviado", many: "correos enviados", hasAmount: false },
  { type: "lead.created", label: "Prospecto creado", one: "prospecto nuevo", many: "prospectos nuevos", hasAmount: false },
];

export const EVENT_TYPE_PATTERN = /^[a-z0-9_]+(\.[a-z0-9_]+)+$/;

const known = (type: string) => EVENT_TYPES.find((item) => item.type === type);
export const eventLabel = (type: string) => known(type)?.label ?? type;
/** Las actividades propias pueden traer monto: sólo se oculta el campo cuando sabemos que no aplica. */
export const eventHasAmount = (type: string) => known(type)?.hasAmount ?? true;

export const ROLE_LABEL: Record<Role, string> = { owner: "Dirección", manager: "Líder", player: "Vendedor" };
export const RARITY_LABEL: Record<Rarity, string> = { common: "Común", rare: "Rara", legendary: "Legendaria" };
export const RARITY_PLURAL: Record<Rarity, string> = { common: "Comunes", rare: "Raras", legendary: "Legendarias" };
export const RARITIES: Rarity[] = ["legendary", "rare", "common"];
export const METRIC_LABEL: Record<Metric, string> = {
  xp: "Puntos ganados",
  event_count: "Cantidad de actividades",
  event_amount: "Monto vendido",
  streak: "Días de racha",
};
const SOURCE_LABEL: Record<string, string> = {
  api: "API",
  hubspot: "HubSpot",
  pipedrive: "Pipedrive",
  gohighlevel: "GoHighLevel",
  n8n: "n8n",
  zapier: "Zapier",
  make: "Make",
  webhook: "Enlace directo",
  manual: "Registro manual",
  demo: "Demo",
};
export const sourceLabel = (source: string) => SOURCE_LABEL[source] ?? source;

/** Meta de una misión o lámina: "10 reuniones agendadas", "$50.000.000 en negocios ganados". */
export function describeGoal(metric: Metric, eventType: string, target: number, currency: string): string {
  if (metric === "xp") return plural(target, "punto", "puntos");
  if (metric === "streak") return `${plural(target, "día", "días")} de racha`;
  const info = known(eventType);
  if (metric === "event_amount") return `${formatMoney(target, currency)} en ${info?.many ?? `“${eventType}”`}`;
  return info ? plural(target, info.one, info.many) : `${formatNumber(target)} de “${eventType}”`;
}

/** Avance corto: "3 de 10", "$12 M de $50 M". */
export function describeProgress(metric: Metric, current: number, target: number, currency: string): string {
  const show = (value: number) => (metric === "event_amount" ? formatMoney(value, currency, true) : formatNumber(value));
  return `${show(current)} de ${show(target)}`;
}

/** El motor guarda puntos por cada 1.000 de moneda; la gente habla de millones (o miles). */
export const pointsPerUnit = (pointsPer1000: number, currency: string) =>
  Number(((pointsPer1000 * amountUnit(currency).size) / 1000).toFixed(4));
export const toPointsPer1000 = (perUnit: number, currency: string) =>
  Number(((perUnit * 1000) / amountUnit(currency).size).toFixed(4));

type RuleShape = Pick<Rule, "points" | "points_per_1000" | "max_points" | "daily_cap" | "min_amount">;

/** "100 puntos + 10 por cada millón" */
export function describeRulePoints(rule: RuleShape, currency: string): string {
  const perUnit = pointsPerUnit(rule.points_per_1000, currency);
  const fixed = plural(rule.points, "punto", "puntos");
  if (!perUnit) return fixed;
  const unit = `por cada ${amountUnit(currency).label}`;
  const variable = formatNumber(perUnit, 2);
  return rule.points ? `${fixed} + ${variable} ${unit}` : `${variable} ${perUnit === 1 ? "punto" : "puntos"} ${unit}`;
}

export function describeRuleLimits(rule: RuleShape, currency: string): string[] {
  const limits: string[] = [];
  if (rule.min_amount) limits.push(`Desde ${formatMoney(rule.min_amount, currency)}`);
  if (rule.max_points) limits.push(`Máximo ${plural(rule.max_points, "punto", "puntos")} cada vez`);
  if (rule.daily_cap) limits.push(rule.daily_cap === 1 ? "Una vez al día" : `Hasta ${formatNumber(rule.daily_cap)} veces al día`);
  return limits;
}

/** Puntos que daría un evento de ese monto; sólo para el ejemplo del formulario, los reales los calcula el motor. */
export function rulePointsFor(rule: RuleShape, amount: number): number {
  const total = Math.round(rule.points + (amount * rule.points_per_1000) / 1000 + 1e-9);
  return rule.max_points ? Math.min(total, rule.max_points) : total;
}
