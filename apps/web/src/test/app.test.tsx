import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { GuestOnly, RequireManager, RequireSession } from "@/features/guards";
import { Providers } from "@/App";
import type { FeedItem, Me } from "@/lib/api";
import { useSession } from "@/lib/session";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import Arena from "@/pages/app/Arena";
import { deal, json, me } from "./fixtures";

type Routes_ = Record<string, () => Response>;

/** Responde por "MÉTODO /ruta"; lo que no se espera devuelve 404. */
function serve(routes: Routes_) {
  const mock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.replace(/^\/api/, "").replace(/\?.*$/, "");
    if (path === "/auth/csrf") return new Response(null, { status: 204 });
    return routes[`${init.method ?? "GET"} ${path}`]?.() ?? json(404, { detail: "No existe." });
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

beforeEach(() => {
  document.cookie = "csrftoken=abc; path=/";
});

function Where() {
  const { pathname, state } = useLocation();
  return <p>{`en ${pathname}${state?.from ? ` desde ${state.from}` : ""}`}</p>;
}

function open(path: string) {
  render(
    <Providers>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/entrar" element={<Where />} />
          </Route>
          <Route path="/app" element={<RequireSession />}>
            <Route index element={<Where />} />
            <Route path="premios" element={<Where />} />
            <Route path="admin" element={<RequireManager />}>
              <Route index element={<Where />} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>
    </Providers>,
  );
}

describe("guardas", () => {
  it("sin sesión manda a entrar y recuerda el destino", async () => {
    serve({ "GET /auth/me": () => json(401, { detail: "Unauthorized" }) });
    open("/app/premios");
    expect(await screen.findByText("en /entrar desde /app/premios")).toBeInTheDocument();
  });
  it("con sesión abierta no muestra la pantalla de entrar", async () => {
    serve({ "GET /auth/me": () => json(200, me()) });
    open("/entrar");
    expect(await screen.findByText("en /app")).toBeInTheDocument();
  });
  it("un vendedor no entra a administración; líder y dirección sí", async () => {
    serve({ "GET /auth/me": () => json(200, me("player")) });
    open("/app/admin");
    expect(await screen.findByText("en /app")).toBeInTheDocument();
  });
  it.each(["manager", "owner"] as const)("%s entra a administración", async (role) => {
    serve({ "GET /auth/me": () => json(200, me(role)) });
    open("/app/admin");
    expect(await screen.findByText("en /app/admin")).toBeInTheDocument();
  });
  it("si el servidor no responde no finge que la sesión terminó", async () => {
    let up = false;
    serve({ "GET /auth/me": () => (up ? json(200, me()) : json(503, null)) });
    open("/app");
    const retry = await screen.findByRole("button", { name: /reintentar/i });
    up = true;
    fireEvent.click(retry);
    expect(await screen.findByText("en /app")).toBeInTheDocument();
  });
});

describe("sesión", () => {
  function Probe() {
    const { me: current, loading, login, logout } = useSession();
    const client = useQueryClient();
    useQuery({ queryKey: ["secreto"], queryFn: () => current!.member.name, enabled: !!current });
    if (loading) return <p>cargando</p>;
    return (
      <>
        <p>{current ? `soy ${current.member.id}` : "nadie"}</p>
        <button onClick={() => void login("ana@acme.co", "clave-larga")}>entrar</button>
        <button onClick={() => void logout()}>salir</button>
        <button onClick={() => client.setQueryData(["de-la-cuenta"], "dato")}>guardar</button>
        <button onClick={() => (document.title = String(client.getQueryData(["de-la-cuenta"])))}>leer</button>
      </>
    );
  }
  const start = (routes: Routes_) => {
    serve(routes);
    render(
      <Providers>
        <Probe />
      </Providers>,
    );
  };
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

  it("entra, sale y no deja datos de una cuenta para la siguiente", async () => {
    start({
      "GET /auth/me": () => json(401, null),
      "POST /auth/login": () => json(200, me("owner", "m7") satisfies Me),
      "POST /auth/logout": () => new Response(null, { status: 204 }),
    });
    await screen.findByText("nadie");
    click("entrar");
    await screen.findByText("soy m7");
    click("guardar");
    click("leer");
    expect(document.title).toBe("dato");
    click("salir");
    await screen.findByText("nadie");
    click("leer");
    expect(document.title).toBe("undefined");
  });

  it("salir con la sesión ya vencida también cierra", async () => {
    start({ "GET /auth/me": () => json(200, me()), "POST /auth/logout": () => json(401, null) });
    await screen.findByText("soy m1");
    click("salir");
    expect(await screen.findByText("nadie")).toBeInTheDocument();
  });
});

describe("doble clic y varias pestañas", () => {
  it("confirmar con doble clic actúa una sola vez y devuelve el foco", async () => {
    const action = vi.fn(async () => "ok");
    function Page() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button onClick={() => setOpen(true)}>abrir</button>
          {open && (
            <ConfirmDialog title="¿Canjear?" description="" confirmLabel="Canjear" action={action} onClose={() => setOpen(false)} />
          )}
        </>
      );
    }
    serve({ "GET /auth/me": () => json(401, null) });
    render(
      <Providers>
        <Page />
      </Providers>,
    );
    const opener = screen.getByRole("button", { name: "abrir" });
    opener.focus();
    fireEvent.click(opener);
    const confirm = screen.getByRole("button", { name: "Canjear" });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(action).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(opener).toHaveFocus());
  });

  it("si en otra pestaña entró otra cuenta, ésta se pone al día al volver", async () => {
    let who = me("owner", "m1");
    serve({ "GET /auth/me": () => json(200, who) });
    function Who() {
      return <p>{`soy ${useSession().me?.member.id}`}</p>;
    }
    render(
      <Providers>
        <Who />
      </Providers>,
    );
    await screen.findByText("soy m1");
    who = me("player", "m2");
    fireEvent(document, new Event("visibilitychange"));
    expect(await screen.findByText("soy m2")).toBeInTheDocument();
  });
});

describe("pantalla de la Arena", () => {
  it("celebra sólo lo que llega después de abrir, aunque falle el CRM", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let feed: FeedItem[] = [deal("viejo")];
      const mock = serve({
        "GET /auth/me": () => json(200, me()),
        "GET /game/leaderboard": () => json(200, []),
        "GET /game/leaderboard/teams": () => json(200, []),
        "GET /game/feed": () => json(200, feed),
        "POST /integrations/crm/refresh": () => json(500, null),
      });
      render(
        <Providers>
          <MemoryRouter initialEntries={["/app/arena"]}>
            <Routes>
              <Route path="/app" element={<RequireSession />}>
                <Route index element={<Where />} />
                <Route path="arena" element={<Arena />} />
              </Route>
            </Routes>
          </MemoryRouter>
        </Providers>,
      );
      expect(await screen.findByText(/Contrato viejo/)).toBeInTheDocument();
      expect(screen.queryByText("Luis Mora cerró un negocio")).not.toBeInTheDocument();

      feed = [deal("nuevo"), ...feed];
      await act(() => vi.advanceTimersByTimeAsync(5_500));
      expect(await screen.findByText("Luis Mora cerró un negocio")).toBeInTheDocument();
      expect(screen.getByText("Contrato nuevo")).toBeInTheDocument();
      expect(screen.getByText("+100 puntos")).toBeInTheDocument();

      const refreshes = () => mock.mock.calls.filter(([url]) => url.endsWith("/crm/refresh")).length;
      expect(refreshes()).toBe(1);
      expect(screen.queryByText(/Sin conexión/)).not.toBeInTheDocument();

      // El primer Esc cierra la celebración; el segundo, la Arena.
      fireEvent.keyDown(window, { key: "Escape" });
      await waitFor(() => expect(screen.queryByText("Luis Mora cerró un negocio")).not.toBeInTheDocument());
      expect(screen.queryByText("en /app")).not.toBeInTheDocument();
      await act(() => vi.advanceTimersByTimeAsync(60_000));
      expect(refreshes()).toBe(2);
      fireEvent.keyDown(window, { key: "Escape" });
      expect(await screen.findByText("en /app")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
