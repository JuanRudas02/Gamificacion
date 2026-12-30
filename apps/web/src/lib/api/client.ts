/** Acceso HTTP a `/api`: sesión por cookie, CSRF y errores siempre en español. */

export class ApiError extends Error {
  /** Código HTTP; 0 cuando no hubo respuesta (sin conexión). */
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

type Query = Record<string, string | number | null | undefined>;
export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Query;
  signal?: AbortSignal;
}

const OFFLINE = "No pudimos conectar con Racha. Revisa tu conexión e inténtalo de nuevo.";

const BY_STATUS: Record<number, string> = {
  400: "No pudimos procesar la solicitud. Revisa los datos.",
  401: "Tu sesión terminó. Entra de nuevo.",
  403: "No tienes permiso para hacer esto.",
  404: "No encontramos lo que buscas. Puede que ya no exista.",
  409: "Esto cambió mientras lo mirabas. Actualiza e inténtalo de nuevo.",
  422: "Hay datos por corregir. Revísalos e inténtalo de nuevo.",
  429: "Hiciste muchos intentos seguidos. Espera un momento.",
};

const FIELDS: Record<string, string> = {
  company: "Empresa",
  name: "Nombre",
  title: "Título",
  email: "Correo",
  password: "Contraseña",
  color: "Color",
  team_id: "Equipo",
  role: "Rol",
  points: "Puntos",
  points_per_1000: "Puntos por monto",
  max_points: "Máximo por evento",
  daily_cap: "Tope diario",
  min_amount: "Monto mínimo",
  event_type: "Actividad",
  type: "Actividad",
  target: "Meta",
  threshold: "Meta",
  reward_points: "Puntos de premio",
  bonus_points: "Puntos de premio",
  starts_at: "Inicio",
  ends_at: "Fin",
  cost: "Costo",
  stock: "Unidades",
  amount: "Monto",
  reason: "Motivo",
  token: "Token",
  url: "Dirección",
  description: "Descripción",
};

interface NinjaIssue {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
}

function issueText({ type = "", msg = "" }: NinjaIssue): string {
  if (type === "missing") return "es obligatorio";
  if (type === "string_too_short") return "es demasiado corto";
  if (type === "string_too_long") return "es demasiado largo";
  if (type.startsWith("greater_than")) return "es un valor muy bajo";
  if (type.startsWith("less_than")) return "es un valor muy alto";
  if (/^(int|float|decimal)_/.test(type)) return "debe ser un número";
  if (/^(date|time)/.test(type)) return "no es una fecha válida";
  // Los validadores propios del servidor ya hablan español: "Value error, <mensaje>".
  if (type === "value_error" && msg.startsWith("Value error, ")) return msg.slice("Value error, ".length);
  return "no es válido";
}

export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (Array.isArray(detail)) {
    const lines = (detail as NinjaIssue[]).map((issue) => {
      const field = [...(issue.loc ?? [])].reverse().find((part) => typeof part === "string" && part in FIELDS);
      const text = issueText(issue);
      if (field) return `${FIELDS[field]}: ${text}.`;
      return issue.type === "value_error" ? `${text[0].toUpperCase()}${text.slice(1)}.` : `Un dato ${text}.`;
    });
    if (lines.length) return [...new Set(lines)].join(" ");
  }
  // El texto genérico de ninja en 401/404 viene en inglés.
  if (typeof detail === "string" && detail && !/^(Unauthorized|Not Found|Forbidden)/i.test(detail)) return detail;
  return BY_STATUS[status] ?? "Algo falló de nuestro lado. Inténtalo de nuevo en un momento.";
}

let onUnauthorized: (() => void) | null = null;
/** La sesión se entera por aquí de que el servidor ya no la reconoce. */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

function csrfCookie(): string | null {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`/api${path}`, { credentials: "same-origin", ...init });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(0, OFFLINE);
  }
}

async function csrfToken(renew = false): Promise<string> {
  if (renew || !csrfCookie()) await send("/auth/csrf", { method: "GET" });
  return csrfCookie() ?? "";
}

function withQuery(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

const isJson = (response: Response) => (response.headers.get("content-type") ?? "").includes("json");

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, query, signal } = options;
  const url = withQuery(path, query);

  const attempt = async (renewCsrf: boolean) => {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET") headers["X-CSRFToken"] = await csrfToken(renewCsrf);
    return send(url, { method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body) });
  };

  let response = await attempt(false);
  // Un 403 puede ser la cookie CSRF vencida: se renueva y se repite una sola vez. Si era por permisos,
  // el servidor vuelve a rechazarlo sin efecto alguno.
  if (response.status === 403 && method !== "GET") response = await attempt(true);

  if (response.status === 204) return undefined as T;

  let data: unknown = null;
  if (isJson(response)) data = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) onUnauthorized?.();
    throw new ApiError(response.status, errorMessage(response.status, data));
  }
  if (data === null) throw new ApiError(response.status, "Recibimos una respuesta que no entendemos. Inténtalo de nuevo.");
  return data as T;
}
