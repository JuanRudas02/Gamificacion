import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";

import { TelegramCard } from "@/features/TelegramCard";
import { createQueryClient } from "@/lib/query-client";
import { json } from "./fixtures";

const url = "https://t.me/RachaBot?start=abc";
const show = () =>
  render(
    <QueryClientProvider client={createQueryClient()}>
      <TelegramCard />
    </QueryClientProvider>,
  );

it("entrega el enlace y se entera sola cuando la persona toca Iniciar", async () => {
  document.cookie = "csrftoken=abc; path=/";
  let connected = false;
  vi.stubGlobal("fetch", async (_: string, init: RequestInit = {}) =>
    init.method === "POST" ? json(200, { url, expires_at: "" }) : json(200, { available: true, connected }),
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Conectar Telegram" }));
  expect(await screen.findByRole("link", { name: "Abrir Telegram" })).toHaveAttribute("href", url);
  connected = true;
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull(), { timeout: 4000 });
  expect(screen.getByText("Avisos por Telegram activos")).toBeInTheDocument();
});

it("no ofrece Telegram si no hay bot", async () => {
  const fetch = vi.fn(async () => json(200, { available: false, connected: false }));
  vi.stubGlobal("fetch", fetch);
  const { container } = show();
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});
