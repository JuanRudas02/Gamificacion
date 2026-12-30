import { Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";

import { AppShell } from "@/components/layout/AppShell";
import { ErrorState } from "@/components/racha";
import { useMe, useSession } from "@/lib/session";
import { PageLoading } from "./states";
import { WinWatcher } from "./WinWatcher";

/** Todo `/app`: sin sesión se va a entrar y vuelve a donde quería ir. */
export function RequireSession() {
  const { me, loading, error, refresh } = useSession();
  const location = useLocation();
  if (!me && loading) return <PageLoading />;
  if (!me && error) {
    return (
      <main className="mx-auto max-w-lg p-6 pt-24">
        <ErrorState error={error} onRetry={() => void refresh()} />
      </main>
    );
  }
  if (!me) return <Navigate to="/entrar" replace state={{ from: location.pathname + location.search }} />;
  // La clave reinicia el estado de las pantallas al cambiar de cuenta.
  return <Outlet key={me.member.id} />;
}

/** Entrar y crear cuenta no tienen sentido con la sesión abierta. */
export function GuestOnly() {
  const { me } = useSession();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  return me ? <Navigate to={from ?? "/app"} replace /> : <Outlet />;
}

export function RequireManager() {
  const { member } = useMe();
  return member.role === "player" ? <Navigate to="/app" replace /> : <Outlet />;
}

export function AppLayout() {
  const { logout } = useSession();
  const me = useMe();
  const navigate = useNavigate();
  const onLogout = async () => {
    try {
      await logout();
      navigate("/entrar", { replace: true });
    } catch (error) {
      toast.error((error as Error).message);
    }
  };
  return (
    <>
      <AppShell me={me} onLogout={onLogout} />
      <WinWatcher />
    </>
  );
}
