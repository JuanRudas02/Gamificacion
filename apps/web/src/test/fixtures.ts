import type { Badge, Dashboard, FeedItem, Me, Role } from "@/lib/api";

export const me = (role: Role = "owner", id = "m1"): Me => ({
  user: { id: "u1", email: "ana@acme.co" },
  org: { id: "o1", name: "Acme", timezone: "America/Bogota", currency: "COP", is_demo: false },
  member: { id, name: "Ana Ruiz", role, team_id: null },
});

export const deal = (id: string, extra: Partial<FeedItem> = {}): FeedItem => ({
  id,
  kind: "rule",
  player: { id: "p1", name: "Luis Mora", team_id: null, team_name: null, team_color: null, level: 2 },
  xp: 100,
  reason: "Negocio ganado",
  event_type: "deal.won",
  title: `Contrato ${id}`,
  amount: 25_000_000,
  occurred_at: new Date().toISOString(),
  ...extra,
});

export const badge = (id: string, earned_at: string | null): Badge => ({
  id,
  name: `Lámina ${id}`,
  description: "",
  icon: "trophy",
  rarity: "common",
  metric: "event_count",
  event_type: "deal.won",
  threshold: 1,
  bonus_points: 50,
  is_active: true,
  earned_at,
  progress: 1,
  earned_count: 1,
});

export const dashboard: Dashboard = {
  xp: 0,
  coins: 0,
  level: { number: 1, name: "Novato", min_xp: 0, next_xp: 500, progress: 0 },
  streak_days: 0,
  best_streak: 0,
  active_today: false,
  rank_week: null,
  player_count: 1,
  xp_week: 0,
  xp_to_next_rank: null,
  last_7_days: [],
  challenges: [],
  recent_badges: [],
};

export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
