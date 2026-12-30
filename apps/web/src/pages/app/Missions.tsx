import { EmptyState, PageHeader } from "@/components/racha";
import { Skeleton } from "@/components/ui/skeleton";
import { MissionCard } from "@/features/MissionCard";
import { QueryView } from "@/features/states";
import type { Challenge } from "@/lib/api";
import { useChallenges } from "@/lib/queries";

const SECTIONS: { status: Challenge["status"]; title: string }[] = [
  { status: "active", title: "En juego" },
  { status: "upcoming", title: "Vienen pronto" },
  { status: "ended", title: "Terminadas" },
];

export default function Missions() {
  const query = useChallenges();
  return (
    <div className="space-y-8">
      <PageHeader title="Misiones" description="Metas con fecha límite. Al cumplirlas ganas puntos extra." />
      <QueryView
        query={query}
        loading={
          <div className="grid gap-4 md:grid-cols-2" role="status" aria-label="Cargando">
            <Skeleton className="h-44" />
            <Skeleton className="h-44" />
            <Skeleton className="h-44" />
          </div>
        }
        empty={
          <EmptyState
            icon="target"
            title="Aún no hay misiones"
            description="Cuando la gerencia publique una, la verás aquí con tu avance."
          />
        }
      >
        {(missions) => (
          <div className="space-y-10">
            {SECTIONS.map(({ status, title }) => {
              const group = missions.filter((mission) => mission.status === status);
              if (!group.length) return null;
              return (
                <section key={status}>
                  <h2 className="mb-4 font-display text-2xl font-semibold">{title}</h2>
                  <div className="grid gap-4 md:grid-cols-2">
                    {group.map((mission) => (
                      <MissionCard key={mission.id} mission={mission} />
                    ))}
                  </div>
                </section>
              );
            })}
          </div>
        )}
      </QueryView>
    </div>
  );
}
