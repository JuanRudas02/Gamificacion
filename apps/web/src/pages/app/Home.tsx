import { Link } from "react-router-dom";

import { EmptyState, LevelBar, PageHeader, Points, Sticker, StreakFlame } from "@/components/racha";
import { Skeleton } from "@/components/ui/skeleton";
import { FeedList } from "@/features/FeedList";
import { MissionCard } from "@/features/MissionCard";
import { ListLoading, QueryView } from "@/features/states";
import { TelegramCard } from "@/features/TelegramCard";
import type { Dashboard } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { useDashboard, useFeed } from "@/lib/queries";
import { useMe } from "@/lib/session";
import { rankMessage } from "@/features/rank-message";

export default function Home() {
  const { member } = useMe();
  const dashboard = useDashboard();
  const feed = useFeed(8);

  return (
    <div className="space-y-10">
      <PageHeader title={`Hola, ${member.name.split(" ")[0]}`} description="Así va tu semana." />

      <QueryView
        query={dashboard}
        loading={
          <div className="space-y-6" role="status" aria-label="Cargando">
            <Skeleton className="h-64 w-full" />
            <div className="grid gap-4 md:grid-cols-2">
              <Skeleton className="h-44" />
              <Skeleton className="h-44" />
            </div>
          </div>
        }
      >
        {(data) => (
          <>
            <Scoreboard data={data} />
            <TelegramCard />
            <ActiveMissions data={data} />
            <LatestStickers data={data} />
          </>
        )}
      </QueryView>

      <section>
        <SectionTitle title="Lo último del equipo" to="/app/ranking" link="Ver ranking" />
        <QueryView
          query={feed}
          loading={<ListLoading rows={4} />}
          empty={
            <EmptyState
              icon="activity"
              title="Todavía no hay actividad"
              description="Cuando alguien del equipo registre una llamada, una reunión o un negocio, aparecerá aquí."
            />
          }
        >
          {(items) => (
            <div className="rounded-lg border bg-card px-5 py-2">
              <FeedList items={items} />
            </div>
          )}
        </QueryView>
      </section>
    </div>
  );
}

function SectionTitle({ title, to, link }: { title: string; to: string; link: string }) {
  return (
    <div className="mb-4 flex items-baseline justify-between gap-4">
      <h2 className="font-display text-2xl font-semibold">{title}</h2>
      <Link to={to} className="shrink-0 text-sm font-semibold text-primary underline-offset-4 hover:underline">
        {link}
      </Link>
    </div>
  );
}

function Scoreboard({ data }: { data: Dashboard }) {
  return (
    <section aria-label="Tu marcador" className="overflow-hidden rounded-lg border bg-card">
      <div className="grid gap-8 bg-primary p-5 text-primary-foreground sm:p-7 md:grid-cols-[1fr_auto] md:items-end">
        <div>
          <p className="text-sm font-medium text-primary-foreground/80">Puntos de esta semana</p>
          <div className="mt-1 flex flex-wrap items-end gap-x-6 gap-y-2">
            <Points value={data.xp_week} kind="xp" size="lg" />
            {data.rank_week && data.xp_week > 0 && (
              <p className="pb-1 font-display text-3xl font-semibold">
                Puesto {data.rank_week}
                <span className="text-xl text-primary-foreground/75"> de {data.player_count}</span>
              </p>
            )}
          </div>
          <p className="mt-3 max-w-md text-lg font-medium">{rankMessage(data)}</p>
        </div>
        <WeekBars days={data.last_7_days} />
      </div>
      <div className="grid gap-6 p-5 sm:p-7 md:grid-cols-[1fr_auto_auto] md:items-center md:gap-10">
        <LevelBar level={data.level} xp={data.xp} />
        <div>
          <StreakFlame days={data.streak_days} active={data.active_today} />
          <p className="mt-1 max-w-52 text-sm text-muted-foreground">{streakMessage(data)}</p>
        </div>
        <div>
          <Points value={data.coins} kind="coins" size="md" />
          <Link to="/app/premios" className="mt-1 block text-sm font-semibold text-primary underline-offset-4 hover:underline">
            Canjear monedas
          </Link>
        </div>
      </div>
    </section>
  );
}

function streakMessage({ active_today, streak_days, best_streak }: Dashboard) {
  if (active_today) return best_streak > streak_days ? `Tu mejor racha es de ${plural(best_streak, "día", "días")}.` : "Es tu mejor racha.";
  return streak_days ? "Registra algo hoy para no perderla." : "Registra tu primera actividad y empieza una.";
}

function WeekBars({ days }: { days: Dashboard["last_7_days"] }) {
  const format = useFormat();
  const top = Math.max(1, ...days.map((day) => day.xp));
  return (
    <ul className="flex h-28 w-full items-end gap-2 md:w-72" aria-label="Puntos de los últimos 7 días">
      {days.map((day, index) => {
        const today = index === days.length - 1;
        const weekday = format.date(day.date, { weekday: "short" }).replace(".", "");
        return (
          <li key={day.date} className="flex h-full flex-1 flex-col items-center justify-end gap-1 text-xs tabular-nums">
            <span>{day.xp > 0 ? format.number(day.xp) : ""}</span>
            <span
              className={`w-full rounded-t-[4px] ${today ? "bg-mango" : "bg-primary-foreground/45"}`}
              style={{ height: `${Math.max(3, (day.xp / top) * 62)}%` }}
            />
            <span className={today ? "font-bold" : "text-primary-foreground/80"}>
              {today ? "hoy" : weekday}
              <span className="sr-only">: {plural(day.xp, "punto", "puntos")}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function ActiveMissions({ data }: { data: Dashboard }) {
  const missions = data.challenges.filter((mission) => mission.status === "active").slice(0, 4);
  return (
    <section>
      <SectionTitle title="Tus misiones" to="/app/misiones" link="Ver todas" />
      {missions.length ? (
        <div className="grid gap-4 md:grid-cols-2">
          {missions.map((mission) => (
            <MissionCard key={mission.id} mission={mission} />
          ))}
        </div>
      ) : (
        <EmptyState
          icon="target"
          title="No hay misiones activas"
          description="Mientras tanto, cada actividad que registres sigue sumando puntos."
        />
      )}
    </section>
  );
}

function LatestStickers({ data }: { data: Dashboard }) {
  return (
    <section>
      <SectionTitle title="Tus últimas láminas" to="/app/album" link="Abrir álbum" />
      {data.recent_badges.length ? (
        <div className="flex gap-4 overflow-x-auto pb-3 pt-1" role="group" aria-label="Tus últimas láminas" tabIndex={0}>
          {data.recent_badges.map((badge) => (
            <div key={badge.id} className="shrink-0">
              <Sticker badge={badge} size="md" />
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          icon="star"
          title="Tu álbum está por estrenar"
          description="Entra al álbum para ver qué lámina tienes más cerca."
        />
      )}
    </section>
  );
}
