import { request } from "./client";
import type {
  ApiKey,
  Badge,
  Challenge,
  CrmConnection,
  Dashboard,
  EventResult,
  EventRow,
  FeedItem,
  InboundHook,
  Insights,
  LeaderboardRow,
  Me,
  MemberRow,
  Org,
  Period,
  Redemption,
  Reward,
  Role,
  Rule,
  Team,
  TeamLeaderboardRow,
  TelegramStatus,
  Webhook,
} from "./types";

export * from "./types";
export { ApiError } from "./client";

export type RuleInput = Omit<Rule, "id">;
export type ChallengeInput = Pick<
  Challenge,
  | "title"
  | "description"
  | "scope"
  | "team_id"
  | "metric"
  | "event_type"
  | "target"
  | "reward_points"
  | "starts_at"
  | "ends_at"
>;
export type BadgeInput = Pick<
  Badge,
  "name" | "description" | "icon" | "rarity" | "metric" | "event_type" | "threshold" | "bonus_points" | "is_active"
>;
export type RewardInput = Omit<Reward, "id">;
export interface MemberInput {
  name: string;
  email: string;
  role: Role;
  team_id: string | null;
}
export interface TeamInput {
  name: string;
  color: string;
}
export interface SignupInput {
  company: string;
  name: string;
  email: string;
  password: string;
}
export interface ManualEventInput {
  member_id: string;
  type: string;
  title?: string;
  amount?: number;
}
export type CrmProvider = CrmConnection["provider"];
export interface SyncResult {
  imported: number;
  scored: number;
  unmatched: number;
}

const get = <T>(path: string, query?: Record<string, string | number | null | undefined>) =>
  request<T>(path, { query });
const post = <T>(path: string, body?: unknown) => request<T>(path, { method: "POST", body });
const patch = <T>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body });
const put = <T>(path: string, body: unknown) => request<T>(path, { method: "PUT", body });
const del = (path: string) => request<void>(path, { method: "DELETE" });
const seg = encodeURIComponent;

/** Crear, editar y borrar un recurso de `/admin`. */
const adminResource = <Row, Input>(name: string) => ({
  create: (body: Input) => post<Row>(`/admin/${name}`, body),
  update: (id: string, body: Partial<Input>) => patch<Row>(`/admin/${name}/${seg(id)}`, body),
  remove: (id: string) => del(`/admin/${name}/${seg(id)}`),
});

export const api = {
  auth: {
    me: () => get<Me>("/auth/me"),
    signup: (body: SignupInput) => post<Me>("/auth/signup", body),
    login: (body: { email: string; password: string }) => post<Me>("/auth/login", body),
    logout: () => post<void>("/auth/logout"),
    demo: () => post<Me>("/auth/demo"),
    /** `is_reset`: la persona ya tiene cuenta y el enlace es para poner una contraseña nueva. */
    invite: (token: string) =>
      get<{ org_name: string; name: string; email: string; is_reset: boolean }>(`/auth/invite/${seg(token)}`),
    acceptInvite: (token: string, password: string) => post<Me>(`/auth/invite/${seg(token)}`, { password }),
  },
  org: {
    update: (body: Partial<Pick<Org, "name" | "timezone" | "currency">>) => patch<Org>("/org", body),
  },
  teams: {
    list: () => get<Team[]>("/teams"),
    create: (body: TeamInput) => post<Team>("/teams", body),
    update: (id: string, body: Partial<TeamInput>) => patch<Team>(`/teams/${seg(id)}`, body),
    remove: (id: string) => del(`/teams/${seg(id)}`),
  },
  members: {
    list: () => get<MemberRow[]>("/members"),
    create: (body: MemberInput) => post<MemberRow>("/members", body),
    update: (id: string, body: Partial<MemberInput & { is_active: boolean }>) =>
      patch<MemberRow>(`/members/${seg(id)}`, body),
    invite: (id: string) => post<{ url: string; expires_at: string }>(`/members/${seg(id)}/invite`),
  },
  game: {
    dashboard: () => get<Dashboard>("/game/dashboard"),
    leaderboard: (period: Period, teamId?: string | null) =>
      get<LeaderboardRow[]>("/game/leaderboard", { period, team_id: teamId }),
    teamLeaderboard: (period: Period) => get<TeamLeaderboardRow[]>("/game/leaderboard/teams", { period }),
    feed: (params: { after?: string; limit?: number } = {}) => get<FeedItem[]>("/game/feed", params),
    challenges: () => get<Challenge[]>("/game/challenges"),
    badges: () => get<Badge[]>("/game/badges"),
    rewards: () => get<Reward[]>("/game/rewards"),
    redeem: (id: string) => post<Redemption>(`/game/rewards/${seg(id)}/redeem`),
    redemptions: () => get<Redemption[]>("/game/redemptions"),
  },
  admin: {
    rules: { list: () => get<Rule[]>("/admin/rules"), ...adminResource<Rule, RuleInput>("rules") },
    challenges: adminResource<Challenge, ChallengeInput>("challenges"),
    badges: adminResource<Badge, BadgeInput>("badges"),
    rewards: { list: () => get<Reward[]>("/admin/rewards"), ...adminResource<Reward, RewardInput>("rewards") },
    redemptions: (status?: Redemption["status"]) => get<Redemption[]>("/admin/redemptions", { status }),
    deliverRedemption: (id: string) => post<Redemption>(`/admin/redemptions/${seg(id)}/deliver`),
    rejectRedemption: (id: string) => post<Redemption>(`/admin/redemptions/${seg(id)}/reject`),
    events: (params: { status?: EventRow["status"]; limit?: number } = {}) => get<EventRow[]>("/admin/events", params),
    createEvent: (body: ManualEventInput) => post<EventResult>("/admin/events", body),
    adjust: (memberId: string, body: { points: number; reason: string }) =>
      post<MemberRow>(`/admin/members/${seg(memberId)}/adjust`, body),
    insights: () => get<Insights>("/admin/insights"),
  },
  telegram: {
    status: () => get<TelegramStatus>("/telegram/link"),
    /** Enlace de un solo uso hacia el bot; vence en 30 minutos. */
    link: () => post<{ url: string; expires_at: string }>("/telegram/link"),
    disconnect: () => del("/telegram/link"),
  },
  integrations: {
    keys: () => get<ApiKey[]>("/integrations/keys"),
    createKey: (name: string) => post<ApiKey & { key: string }>("/integrations/keys", { name }),
    removeKey: (id: string) => del(`/integrations/keys/${seg(id)}`),
    crm: () => get<CrmConnection[]>("/integrations/crm"),
    connectCrm: (provider: CrmProvider, token: string) =>
      put<CrmConnection>(`/integrations/crm/${provider}`, { token }),
    disconnectCrm: (provider: CrmProvider) => del(`/integrations/crm/${provider}`),
    syncCrm: (provider: CrmProvider) => post<SyncResult>(`/integrations/crm/${provider}/sync`),
    /** Pide traer lo nuevo del CRM si ya pasó un minuto; `synced` dice si hubo sincronización. */
    refreshCrm: () => post<{ synced: boolean }>("/integrations/crm/refresh"),
    hooks: () => get<InboundHook[]>("/integrations/hooks"),
    /** Crea el enlace; si ya había uno, lo reemplaza y el anterior deja de servir. */
    createHook: (provider: InboundHook["provider"]) => post<InboundHook>(`/integrations/hooks/${provider}`),
    removeHook: (provider: InboundHook["provider"]) => del(`/integrations/hooks/${provider}`),
    webhooks: () => get<Webhook[]>("/integrations/webhooks"),
    createWebhook: (url: string) => post<Webhook & { secret: string }>("/integrations/webhooks", { url }),
    removeWebhook: (id: string) => del(`/integrations/webhooks/${seg(id)}`),
    testWebhook: (id: string) => post<Webhook>(`/integrations/webhooks/${seg(id)}/test`),
  },
};
