/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, ApiError, type Me, type SignupInput } from "./api";
import { setUnauthorizedHandler } from "./api/client";

export interface Session {
  me: Me | null;
  loading: boolean;
  /** No se pudo saber si hay sesión (servidor caído o sin red). */
  error: Error | null;
  refresh: () => Promise<void>;
  login: (email: string, password: string) => Promise<Me>;
  signup: (input: SignupInput) => Promise<Me>;
  startDemo: () => Promise<Me>;
  acceptInvite: (token: string, password: string) => Promise<Me>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  // Ningún dato de una cuenta debe quedar a la vista de la siguiente.
  const change = useCallback(
    (next: Me | null) => {
      queryClient.clear();
      setError(null);
      setMe(next);
    },
    [queryClient],
  );

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      setMe(await api.auth.me());
      setError(null);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) change(null);
      else setError(cause as Error);
    } finally {
      setLoading(false);
    }
  }, [change]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      change(null);
      toast.info("Tu sesión terminó. Entra de nuevo y sigues donde ibas.", { id: "sesion" });
    });
    return () => setUnauthorizedHandler(null);
  }, [change]);

  // Otra pestaña pudo salir o entrar con otra cuenta: al volver a ésta se confirma quién está en sesión,
  // para no mezclar el nombre de una persona con los datos de otra.
  const mine = me?.member.id;
  useEffect(() => {
    if (!mine) return;
    const check = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const now = await api.auth.me();
        if (now.member.id !== mine) change(now);
      } catch (cause) {
        if (cause instanceof ApiError && cause.status === 401) change(null);
      }
    };
    document.addEventListener("visibilitychange", check);
    return () => document.removeEventListener("visibilitychange", check);
  }, [mine, change]);

  const value = useMemo<Session>(() => {
    const enter = async (request: Promise<Me>) => {
      const next = await request;
      change(next);
      return next;
    };
    return {
      me,
      loading,
      error,
      refresh,
      login: (email, password) => enter(api.auth.login({ email, password })),
      signup: (input) => enter(api.auth.signup(input)),
      startDemo: () => enter(api.auth.demo()),
      acceptInvite: (token, password) => enter(api.auth.acceptInvite(token, password)),
      logout: async () => {
        try {
          await api.auth.logout();
        } catch (cause) {
          // Si la sesión ya no existía, salir es justo lo que se quería.
          if (!(cause instanceof ApiError && cause.status === 401)) throw cause;
        }
        change(null);
      },
    };
  }, [me, loading, error, refresh, change]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession debe usarse dentro de <SessionProvider>");
  return session;
}

/** Datos de la persona en sesión, para pantallas que sólo existen dentro de `/app`. */
export function useMe(): Me {
  const { me } = useSession();
  if (!me) throw new Error("useMe sólo puede usarse con la sesión iniciada");
  return me;
}
