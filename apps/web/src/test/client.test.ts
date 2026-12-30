import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "@/lib/api";
import { errorMessage, setUnauthorizedHandler } from "@/lib/api/client";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json; charset=utf-8" } });
const setCsrf = (value: string) => (document.cookie = `csrftoken=${value}; path=/`);
const clearCsrf = () => (document.cookie = "csrftoken=; path=/; max-age=0");

function mockFetch(handler: (url: string, init: RequestInit) => Response | Promise<Response>) {
  const mock = vi.fn(async (url: string, init: RequestInit = {}) => handler(url, init));
  vi.stubGlobal("fetch", mock);
  return mock;
}

beforeEach(clearCsrf);

describe("CSRF", () => {
  it("pide la cookie si falta y la manda en la cabecera", async () => {
    const mock = mockFetch((url) => {
      if (url !== "/api/auth/csrf") return json(200, { id: "1" });
      setCsrf("abc");
      return new Response(null, { status: 204 });
    });
    await api.auth.demo();
    expect(mock.mock.calls.map(([url]) => url)).toEqual(["/api/auth/csrf", "/api/auth/demo"]);
    const init = mock.mock.calls[1][1]!;
    expect(init.credentials).toBe("same-origin");
    expect((init.headers as Record<string, string>)["X-CSRFToken"]).toBe("abc");
  });

  it("no la pide para leer", async () => {
    const mock = mockFetch(() => json(200, []));
    await api.teams.list();
    expect(mock).toHaveBeenCalledTimes(1);
  });

  it("ante un 403 renueva el token y repite una sola vez", async () => {
    setCsrf("viejo");
    const mock = mockFetch((url, init) => {
      if (url === "/api/auth/csrf") {
        setCsrf("nuevo");
        return new Response(null, { status: 204 });
      }
      const token = (init.headers as Record<string, string>)["X-CSRFToken"];
      return token === "nuevo" ? json(200, { id: "1" }) : new Response("<h1>403</h1>", { status: 403 });
    });
    await expect(api.integrations.createKey("ERP")).resolves.toEqual({ id: "1" });
    expect(mock).toHaveBeenCalledTimes(3);

    const denied = mockFetch((url) =>
      url === "/api/auth/csrf" ? new Response(null, { status: 204 }) : json(403, { detail: "Sólo Dirección." }),
    );
    await expect(api.integrations.createKey("ERP")).rejects.toMatchObject({ status: 403, message: "Sólo Dirección." });
    expect(denied).toHaveBeenCalledTimes(3);
  });
});

describe("respuestas", () => {
  it("arma la consulta sin los filtros vacíos", async () => {
    const mock = mockFetch(() => json(200, []));
    await api.game.leaderboard("week", null);
    await api.admin.events({ status: "unmatched", limit: 8 });
    expect(mock.mock.calls.map(([url]) => url)).toEqual([
      "/api/game/leaderboard?period=week",
      "/api/admin/events?status=unmatched&limit=8",
    ]);
  });

  it("acepta un 204 sin cuerpo", async () => {
    setCsrf("abc");
    mockFetch(() => new Response(null, { status: 204 }));
    await expect(api.teams.remove("1")).resolves.toBeUndefined();
  });

  it("no toma por bueno un 200 que no es JSON", async () => {
    mockFetch(() => new Response("<html>", { status: 200, headers: { "content-type": "text/html" } }));
    await expect(api.teams.list()).rejects.toBeInstanceOf(ApiError);
  });

  it("explica en español que no hay conexión", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.teams.list()).rejects.toMatchObject({ status: 0, message: expect.stringMatching(/conexión/) });
  });

  it("avisa que la sesión terminó, salvo en las rutas de cuenta", async () => {
    const expired = vi.fn();
    setUnauthorizedHandler(expired);
    mockFetch(() => json(401, { detail: "Unauthorized" }));
    await expect(api.auth.me()).rejects.toMatchObject({ status: 401 });
    expect(expired).not.toHaveBeenCalled();
    await expect(api.game.dashboard()).rejects.toMatchObject({ message: "Tu sesión terminó. Entra de nuevo." });
    expect(expired).toHaveBeenCalledOnce();
    setUnauthorizedHandler(null);
  });
});

describe("errorMessage", () => {
  it("usa el mensaje del servidor", () => {
    expect(errorMessage(409, { detail: "Te faltan monedas." })).toBe("Te faltan monedas.");
  });
  it("traduce los 422 de ninja", () => {
    const detail = [
      { type: "missing", loc: ["body", "data", "email"], msg: "Field required" },
      { type: "greater_than_equal", loc: ["body", "data", "points"], msg: "Input should be…" },
      { type: "value_error", loc: ["body", "data"], msg: "Value error, la misión debe terminar después de empezar" },
    ];
    expect(errorMessage(422, { detail })).toBe(
      "Correo: es obligatorio. Puntos: es un valor muy bajo. La misión debe terminar después de empezar.",
    );
  });
  it("tiene un texto para cualquier falla", () => {
    expect(errorMessage(500, null)).toMatch(/Algo falló/);
  });
});
