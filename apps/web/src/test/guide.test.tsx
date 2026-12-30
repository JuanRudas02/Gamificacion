import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";

import { Providers } from "@/App";
import Guide from "@/pages/public/Guide";
import { json } from "./fixtures";

it("un enlace para vendedores abre su parte sin pedir sesión", async () => {
  vi.stubGlobal("fetch", async () => json(401, { detail: "Unauthorized" }));
  render(
    <Providers>
      <MemoryRouter initialEntries={["/guia?para=vendedor"]}>
        <Guide />
      </MemoryRouter>
    </Providers>,
  );
  expect(await screen.findByRole("tab", { name: "Vendedor" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("heading", { name: "Recibe tus puntos por Telegram" })).toBeInTheDocument();
  expect(screen.queryByText(/Trata el enlace como una contraseña/)).toBeNull();
});
