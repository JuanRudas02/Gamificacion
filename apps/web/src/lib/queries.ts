/** Lecturas de la API. Una clave por recurso, para compartir caché entre pantallas. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, type EventRow, type Period, type Redemption } from "./api";

/**
 * `live` es para la Arena: sondea cada 5 s. TanStack Query detiene los intervalos con la pestaña
 * oculta y, con `staleTime: 0`, se pone al día apenas vuelve a verse.
 */
interface LiveOption {
  live?: boolean;
}
const pace = (live?: boolean) => (live ? { refetchInterval: 5_000, staleTime: 0 } : { refetchInterval: 60_000 });

export const useDashboard = () =>
  useQuery({ queryKey: ["dashboard"], queryFn: api.game.dashboard, refetchInterval: 60_000 });
export const useLeaderboard = (period: Period, teamId: string | null = null, options: LiveOption = {}) =>
  useQuery({
    queryKey: ["leaderboard", period, teamId],
    queryFn: () => api.game.leaderboard(period, teamId),
    ...pace(options.live),
  });
export const useTeamLeaderboard = (period: Period, options: LiveOption & { enabled?: boolean } = {}) =>
  useQuery({
    queryKey: ["leaderboard-teams", period],
    queryFn: () => api.game.teamLeaderboard(period),
    enabled: options.enabled ?? true,
    ...pace(options.live),
  });
export const useFeed = (limit: number, options: LiveOption = {}) =>
  useQuery({ queryKey: ["feed", limit], queryFn: () => api.game.feed({ limit }), ...pace(options.live) });
export const useChallenges = () => useQuery({ queryKey: ["challenges"], queryFn: api.game.challenges });
export const useBadges = () => useQuery({ queryKey: ["badges"], queryFn: api.game.badges });
export const useRewards = () => useQuery({ queryKey: ["rewards"], queryFn: api.game.rewards });
export const useMyRedemptions = () => useQuery({ queryKey: ["redemptions"], queryFn: api.game.redemptions });

export const useTeams = () => useQuery({ queryKey: ["teams"], queryFn: api.teams.list });
export const useMembers = () => useQuery({ queryKey: ["members"], queryFn: api.members.list });
export const useInsights = () => useQuery({ queryKey: ["admin", "insights"], queryFn: api.admin.insights });
export const useRules = () => useQuery({ queryKey: ["admin", "rules"], queryFn: api.admin.rules.list });
export const useAdminRewards = () => useQuery({ queryKey: ["admin", "rewards"], queryFn: api.admin.rewards.list });
export const useAdminRedemptions = (status?: Redemption["status"]) =>
  useQuery({ queryKey: ["admin", "redemptions", status ?? "all"], queryFn: () => api.admin.redemptions(status) });
export const useEvents = (status: EventRow["status"] | undefined, limit: number) =>
  useQuery({ queryKey: ["admin", "events", status ?? "all", limit], queryFn: () => api.admin.events({ status, limit }) });

export const useApiKeys = (enabled: boolean) =>
  useQuery({ queryKey: ["integrations", "keys"], queryFn: api.integrations.keys, enabled });
export const useWebhooks = (enabled: boolean) =>
  useQuery({ queryKey: ["integrations", "webhooks"], queryFn: api.integrations.webhooks, enabled });
/** `waiting`: la persona está en Telegram terminando de conectarse. */
export const useTelegram = (waiting = false) =>
  useQuery({
    queryKey: ["telegram"],
    queryFn: api.telegram.status,
    refetchInterval: waiting ? 2_000 : false,
    staleTime: waiting ? 0 : undefined,
  });
export const useHooks = () =>
  useQuery({ queryKey: ["integrations", "hooks"], queryFn: api.integrations.hooks, refetchInterval: 5_000 });
export const useCrm = () => useQuery({ queryKey: ["integrations", "crm"], queryFn: api.integrations.crm });

/**
 * Mientras la Arena está abierta pide traer lo nuevo del CRM una vez por minuto. El servidor decide si toca.
 * Es una mejora de frescura: si falla, la pantalla sigue con su sondeo normal.
 */
export function useCrmRefresh() {
  const client = useQueryClient();
  useQuery({
    queryKey: ["crm-refresh"],
    queryFn: async () => {
      const result = await api.integrations.refreshCrm();
      if (result.synced) {
        for (const key of ["feed", "leaderboard", "leaderboard-teams"]) void client.invalidateQueries({ queryKey: [key] });
      }
      return result;
    },
    refetchInterval: 60_000,
    staleTime: 60_000,
    gcTime: 0,
    retry: false,
  });
}

/** Acción de un botón: avisa en un toast si salió bien o por qué falló. */
export function useAction<Input, Output>(
  action: (input: Input) => Promise<Output>,
  options: { success?: string | ((output: Output) => string); onSuccess?: (output: Output, input: Input) => void } = {},
) {
  return useMutation({
    mutationFn: action,
    onSuccess: (output, input) => {
      const { success } = options;
      if (success) toast.success(typeof success === "function" ? success(output) : success);
      options.onSuccess?.(output, input);
    },
    onError: (error) => toast.error(error.message),
  });
}
