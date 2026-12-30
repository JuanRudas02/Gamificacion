import type { ReactNode } from "react";
import { Check } from "lucide-react";

import { Points, ProgressTrack } from "@/components/racha";
import type { Challenge } from "@/lib/api";
import { dayInZone, plural, useFormat } from "@/lib/format";
import { describeGoal, describeProgress } from "./vocabulary";

/** Días de calendario que faltan, en la zona de la organización. */
function daysBetween(fromIso: string, toIso: string, timeZone: string) {
  const day = (iso: string) => Date.parse(dayInZone(new Date(iso), timeZone));
  return Math.round((day(toIso) - day(fromIso)) / 86_400_000);
}

export function MissionCard({ mission, actions }: { mission: Challenge; actions?: ReactNode }) {
  const format = useFormat();
  const now = new Date().toISOString();
  const left = daysBetween(now, mission.ends_at, format.timeZone);
  const when =
    mission.status === "ended"
      ? `Terminó el ${format.date(mission.ends_at)}`
      : mission.status === "upcoming"
        ? `Empieza el ${format.date(mission.starts_at)}`
        : left <= 0
          ? "Termina hoy"
          : left === 1
            ? "Termina mañana"
            : `Quedan ${left} días`;
  const audience =
    mission.scope === "team" ? `En equipo${mission.team_name ? `: ${mission.team_name}` : ""}` : (mission.team_name ?? "Individual");

  return (
    <article className="flex flex-col gap-4 rounded-lg border bg-card p-5">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className="font-display text-xl font-semibold leading-tight">{mission.title}</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            {mission.description || describeGoal(mission.metric, mission.event_type, mission.target, format.currency)}
          </p>
        </div>
        <Points value={mission.reward_points} signed className="shrink-0" />
      </div>
      {mission.status !== "upcoming" && (
        <div>
          <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
            <span className="font-semibold tabular-nums">
              {describeProgress(mission.metric, mission.current, mission.target, format.currency)}
            </span>
            {mission.completed && (
              <span className="inline-flex items-center gap-1.5 font-semibold text-success">
                <Check className="size-4" aria-hidden />
                Cumplida
              </span>
            )}
          </div>
          <ProgressTrack value={mission.progress} tone={mission.completed ? "success" : "mango"} />
        </div>
      )}
      <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
        <span>{audience}</span>
        <span className={mission.status === "active" && left <= 1 ? "font-semibold text-foreground" : undefined}>{when}</span>
        {mission.completed_count > 0 && (
          <span>{plural(mission.completed_count, "persona la cumplió", "personas la cumplieron")}</span>
        )}
      </div>
      {actions}
    </article>
  );
}
