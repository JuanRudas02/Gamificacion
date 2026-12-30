import { lazy, Suspense, useState, type ReactNode } from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Toaster } from "@/components/ui/sonner";
import { AppLayout, GuestOnly, RequireManager, RequireSession } from "@/features/guards";
import { PageLoading } from "@/features/states";
import { createQueryClient } from "@/lib/query-client";
import { SessionProvider } from "@/lib/session";

const Landing = lazy(() => import("@/pages/public/Landing"));
const Login = lazy(() => import("@/pages/public/Login"));
const Signup = lazy(() => import("@/pages/public/Signup"));
const Invite = lazy(() => import("@/pages/public/Invite"));
const Guide = lazy(() => import("@/pages/public/Guide"));
const NotFound = lazy(() => import("@/pages/public/NotFound"));

const Home = lazy(() => import("@/pages/app/Home"));
const Ranking = lazy(() => import("@/pages/app/Ranking"));
const Missions = lazy(() => import("@/pages/app/Missions"));
const Album = lazy(() => import("@/pages/app/Album"));
const Rewards = lazy(() => import("@/pages/app/Rewards"));
const Arena = lazy(() => import("@/pages/app/Arena"));

const Overview = lazy(() => import("@/pages/app/admin/Overview"));
const Rules = lazy(() => import("@/pages/app/admin/Rules"));
const Game = lazy(() => import("@/pages/app/admin/Game"));
const Team = lazy(() => import("@/pages/app/admin/Team"));
const Integrations = lazy(() => import("@/pages/app/admin/Integrations"));

export function AppRoutes() {
  return (
    <Suspense fallback={<PageLoading />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route element={<GuestOnly />}>
          <Route path="/entrar" element={<Login />} />
          <Route path="/crear" element={<Signup />} />
        </Route>
        <Route path="/guia" element={<Guide />} />
        <Route path="/invitacion/:token" element={<Invite />} />

        <Route path="/app" element={<RequireSession />}>
          <Route path="arena" element={<Arena />} />
          <Route element={<AppLayout />}>
            <Route index element={<Home />} />
            <Route path="ranking" element={<Ranking />} />
            <Route path="misiones" element={<Missions />} />
            <Route path="album" element={<Album />} />
            <Route path="premios" element={<Rewards />} />
            <Route path="admin" element={<RequireManager />}>
              <Route index element={<Overview />} />
              <Route path="reglas" element={<Rules />} />
              <Route path="juego" element={<Game />} />
              <Route path="equipo" element={<Team />} />
              <Route path="integraciones" element={<Integrations />} />
            </Route>
            <Route path="*" element={<Navigate to="/app" replace />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient);
  return (
    <QueryClientProvider client={queryClient}>
      <SessionProvider>{children}</SessionProvider>
    </QueryClientProvider>
  );
}

export default function App() {
  return (
    <Providers>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AppRoutes />
      </BrowserRouter>
      <Toaster theme="light" position="top-center" />
    </Providers>
  );
}
