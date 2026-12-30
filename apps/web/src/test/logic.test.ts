import { describe, expect, it } from "vitest";

import { detectWins } from "@/features/arena";
import { rankMessage } from "@/features/rank-message";
import {
  describeGoal,
  describeRuleLimits,
  describeRulePoints,
  pointsPerUnit,
  rulePointsFor,
  toPointsPer1000,
} from "@/features/vocabulary";
import { detectPersonalWins } from "@/features/wins";
import { dayInZone, formatMoney, zonedDayBoundary } from "@/lib/format";
import { parseNumber } from "@/lib/forms";
import { badge, dashboard, deal } from "./fixtures";

/** es-CO separa el símbolo con un espacio duro; aquí no importa cuál. */
const plain = (text: string) => text.replace(/\s/g, " ");

describe("Arena", () => {
  it("no celebra lo que ya estaba al abrir", () => {
    const { seen, deals } = detectWins(null, [deal("b"), deal("a")]);
    expect(deals).toEqual([]);
    expect(seen).toEqual(new Set(["a", "b"]));
  });

  it("celebra cada negocio nuevo una vez y en orden", () => {
    const first = detectWins(new Set(["a"]), [deal("c"), deal("b"), deal("a")]);
    expect(first.deals.map((item) => item.title)).toEqual(["Contrato b", "Contrato c"]);
    expect(detectWins(first.seen, [deal("c"), deal("b"), deal("a")]).deals).toEqual([]);
  });

  it("también celebra el primer negocio de un feed que empezó vacío", () => {
    const { seen } = detectWins(null, []);
    expect(detectWins(seen, [deal("a")]).deals).toHaveLength(1);
  });

  it("ignora otras actividades, láminas y negocios viejos", () => {
    const old = new Date(Date.now() - 10 * 86_400_000).toISOString();
    const feed = [
      deal("a", { event_type: "call.logged" }),
      deal("b", { kind: "badge", event_type: null }),
      deal("c", { occurred_at: old }),
    ];
    expect(detectWins(new Set(), feed).deals).toEqual([]);
  });

  it("une las reglas que premian el mismo negocio", () => {
    const same = { title: "Alpina", occurred_at: new Date().toISOString() };
    const { deals } = detectWins(new Set(), [deal("a", { ...same, xp: 100 }), deal("b", { ...same, xp: 40 })]);
    expect(deals).toHaveLength(1);
    expect(deals[0].xp).toBe(140);
  });

  it("no tapa la pantalla tras una importación grande", () => {
    const feed = Array.from({ length: 30 }, (_, index) => deal(String(30 - index)));
    const { deals } = detectWins(new Set(), feed);
    expect(deals.map((item) => item.title)).toEqual(["26", "27", "28", "29", "30"].map((id) => `Contrato ${id}`));
  });
});

describe("celebraciones personales", () => {
  const level = (number: number) => ({ ...dashboard.level, number, name: `Nivel ${number}` });
  it("la primera visita sólo toma nota", () => {
    const result = detectPersonalWins(null, { level: level(3), recent_badges: [badge("a", "2026-01-01T00:00:00Z")] });
    expect(result.wins).toEqual([]);
    expect(result.mark).toEqual({ level: 3, badgeAt: Date.parse("2026-01-01T00:00:00Z") });
  });
  it("celebra láminas nuevas y luego el nivel, una sola vez", () => {
    const data = { level: level(4), recent_badges: [badge("b", "2026-02-01T00:00:00Z"), badge("a", "2026-01-01T00:00:00Z")] };
    const { mark, wins } = detectPersonalWins({ level: 3, badgeAt: Date.parse("2026-01-01T00:00:00Z") }, data);
    expect(wins.map((win) => win.kind)).toEqual(["badge", "level"]);
    expect(detectPersonalWins(mark, data).wins).toEqual([]);
  });
});

describe("reglas en palabras", () => {
  const rule = { points: 100, points_per_1000: 0.01, max_points: null, daily_cap: null, min_amount: null };
  it("habla de millones en pesos y de miles en dólares", () => {
    expect(describeRulePoints(rule, "COP")).toBe("100 puntos + 10 por cada millón");
    expect(describeRulePoints({ ...rule, points: 0, points_per_1000: 2 }, "USD")).toBe("2 puntos por cada mil");
    expect(describeRulePoints({ ...rule, points_per_1000: 0 }, "COP")).toBe("100 puntos");
  });
  it("convierte de ida y vuelta sin perder precisión", () => {
    for (const perUnit of [0.1, 0.5, 1, 7.5, 10, 250]) {
      expect(pointsPerUnit(toPointsPer1000(perUnit, "COP"), "COP")).toBe(perUnit);
      expect(pointsPerUnit(toPointsPer1000(perUnit, "USD"), "USD")).toBe(perUnit);
    }
  });
  it("calcula el ejemplo respetando el máximo", () => {
    expect(rulePointsFor(rule, 25_000_000)).toBe(350);
    // El motor redondea al más cercano: 100 + 0,75.
    expect(rulePointsFor(rule, 75_000)).toBe(101);
    expect(rulePointsFor({ ...rule, max_points: 300 }, 25_000_000)).toBe(300);
  });
  it("nombra topes y metas", () => {
    const limits = describeRuleLimits({ ...rule, max_points: 500, daily_cap: 20, min_amount: 1_000_000 }, "COP");
    expect(limits.map(plain)).toEqual(["Desde $ 1.000.000", "Máximo 500 puntos cada vez", "Hasta 20 veces al día"]);
    expect(describeGoal("event_count", "meeting.booked", 1, "COP")).toBe("1 reunión agendada");
    expect(plain(describeGoal("event_amount", "deal.won", 5e7, "COP"))).toBe("$ 50.000.000 en negocios ganados");
  });
});

describe("mensaje del puesto", () => {
  const data = { rank_week: 4, xp_week: 200, xp_to_next_rank: 120, player_count: 12 };
  it("dice cuánto falta para el siguiente puesto", () => {
    expect(rankMessage(data)).toBe("Te faltan 120 puntos para alcanzar el puesto 3.");
    expect(rankMessage({ ...data, xp_to_next_rank: 1 })).toMatch(/^Te falta 1 punto /);
    expect(rankMessage({ ...data, rank_week: 1, xp_to_next_rank: null })).toMatch(/primero/);
    expect(rankMessage({ ...data, xp_week: 0 })).toMatch(/próxima actividad/);
  });
});

describe("números y fechas", () => {
  it("lee números como se escriben aquí", () => {
    const cases: [string, number | null][] = [
      ["1.500.000", 1_500_000],
      ["$ 25.000.000,50", 25_000_000.5],
      ["1,000,000", 1_000_000],
      ["1.500", 1500],
      ["0,5", 0.5],
      ["0.5", 0.5],
      ["-20", -20],
      ["", null],
    ];
    for (const [text, value] of cases) expect(parseNumber(text), text).toBe(value);
    expect(parseNumber("12 abc")).toBeNaN();
  });
  it("arma el día completo en la zona de la empresa", () => {
    expect(zonedDayBoundary("2026-03-02", "America/Bogota", "start")).toBe("2026-03-02T05:00:00.000Z");
    expect(zonedDayBoundary("2026-03-02", "America/Bogota", "end")).toBe("2026-03-03T04:59:59.000Z");
    // Madrid cambia de hora el 29 de marzo de 2026: el día empieza en +1 y termina en +2.
    expect(zonedDayBoundary("2026-03-29", "Europe/Madrid", "start")).toBe("2026-03-28T23:00:00.000Z");
    expect(zonedDayBoundary("2026-03-29", "Europe/Madrid", "end")).toBe("2026-03-29T21:59:59.000Z");
    expect(dayInZone(new Date("2026-03-03T04:59:59Z"), "America/Bogota")).toBe("2026-03-02");
  });
  it("escribe dinero", () => {
    expect(plain(formatMoney(25_000_000, "COP"))).toBe("$ 25.000.000");
    expect(plain(formatMoney(49_000_000, "COP", true))).toBe("$ 49 M");
  });
});
