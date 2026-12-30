import { MutationCache, QueryClient } from "@tanstack/react-query";

import { ApiError } from "./api";

export function createQueryClient() {
  const client: QueryClient = new QueryClient({
    // Un punto otorgado mueve ranking, misiones, láminas y saldos: tras cualquier cambio se refresca lo visible.
    mutationCache: new MutationCache({ onSuccess: () => void client.invalidateQueries() }),
    defaultOptions: {
      queries: {
        staleTime: 20_000,
        // Reintentar un 4xx no lo arregla; una caída momentánea sí.
        retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
  return client;
}
