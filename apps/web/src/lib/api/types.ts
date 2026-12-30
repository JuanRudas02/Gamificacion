/** Contrato de la API (snake_case, igual que Django). Fechas ISO 8601; ids UUID. */
export type Role = "owner" | "manager" | "player";
export type Period = "week" | "month" | "all";
export type Metric = "xp" | "event_count" | "event_amount" | "streak";
export type Rarity = "common" | "rare" | "legendary";

export interface Org { id: string; name: string; timezone: string; currency: string; is_demo: boolean }
export interface Team { id: string; name: string; color: string; member_count: number }
export interface Level { number: number; name: string; min_xp: number; next_xp: number | null; progress: number /* 0..1 */ }
export interface PlayerRef { id: string; name: string; team_id: string | null; team_name: string | null; team_color: string | null; level: number }

export interface Me {
  user: { id: string; email: string };
  org: Org;
  member: { id: string; name: string; role: Role; team_id: string | null };
}

export interface Badge {
  id: string; name: string; description: string; icon: string; rarity: Rarity;
  metric: Metric; event_type: string; threshold: number; bonus_points: number; is_active: boolean;
  earned_at: string | null; progress: number /* 0..1 del usuario actual */; earned_count: number;
}
export interface Challenge {
  id: string; title: string; description: string; scope: "individual" | "team";
  team_id: string | null; team_name: string | null; metric: Metric; event_type: string;
  target: number; reward_points: number; starts_at: string; ends_at: string;
  status: "upcoming" | "active" | "ended"; current: number /* avance mío o de mi equipo */;
  progress: number; completed: boolean; completed_count: number;
}
export interface FeedItem {
  id: string; kind: "rule" | "challenge" | "badge" | "adjustment"; player: PlayerRef; xp: number; reason: string;
  event_type: string | null; title: string | null; amount: number | null; occurred_at: string;
}
export interface Dashboard {
  xp: number; coins: number; level: Level; streak_days: number; best_streak: number;
  active_today: boolean; rank_week: number | null; player_count: number; xp_week: number;
  xp_to_next_rank: number | null; last_7_days: { date: string; xp: number }[];
  challenges: Challenge[]; recent_badges: Badge[];
}
export interface LeaderboardRow { rank: number; player: PlayerRef; xp: number; streak_days: number; deals_won: number; amount_won: number; is_me: boolean }
export interface TeamLeaderboardRow { rank: number; team: Team; xp: number; xp_per_member: number }

export interface Reward { id: string; name: string; description: string; icon: string; cost: number; stock: number | null; is_active: boolean }
export interface Redemption { id: string; reward: Reward; player: PlayerRef; cost: number; status: "pending" | "delivered" | "rejected"; created_at: string; resolved_at: string | null }

export interface MemberRow { id: string; name: string; email: string; role: Role; team_id: string | null; is_active: boolean; has_account: boolean; xp: number; coins: number; level: number; streak_days: number; last_active_on: string | null }
export interface Rule { id: string; name: string; event_type: string; points: number; points_per_1000: number; max_points: number | null; daily_cap: number | null; min_amount: number | null; is_active: boolean }
export interface EventRow { id: string; source: string; external_id: string; type: string; player: PlayerRef | null; player_email: string; title: string; amount: number | null; status: "scored" | "no_rule" | "unmatched"; points: number; occurred_at: string }
export interface Insights {
  active_players: number; player_count: number; events_30d: number; unmatched_30d: number;
  amount_won_30d: number; amount_won_prev_30d: number; deals_won_30d: number; deals_won_prev_30d: number;
  daily: { date: string; events: number; xp: number }[]; at_risk: MemberRow[] /* sin actividad hace 3+ días hábiles */;
}

export interface ApiKey { id: string; name: string; prefix: string; created_at: string; last_used_at: string | null }
export interface CrmConnection { provider: "hubspot" | "pipedrive"; connected: boolean; status: "ok" | "error" | null; last_error: string; last_synced_at: string | null }
/** `available`: Racha tiene bot configurado. */
export interface TelegramStatus { available: boolean; connected: boolean }
/** Enlace de entrada. `path` es secreto: sólo llega a Dirección. */
export interface InboundHook { provider: "gohighlevel" | "n8n" | "zapier" | "make" | "webhook"; connected: boolean; path: string | null; last_received_at: string | null; last_error: string }
export interface Webhook { id: string; url: string; is_active: boolean; last_status: number | null; last_delivery_at: string | null }
export interface EventResult { id: string; status: "scored" | "no_rule" | "unmatched"; duplicate: boolean; points: number; badges: string[]; challenges: string[] }
