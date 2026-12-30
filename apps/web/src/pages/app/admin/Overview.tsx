import { useState } from "react";
import { ArrowDown, ArrowUp, Check, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { EmptyState, PageHeader, StreakFlame } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ActivityDialog } from "@/features/ActivityDialog";
import { ListLoading, QueryView } from "@/features/states";
import { eventLabel, sourceLabel } from "@/features/vocabulary";
import type { EventRow, Insights, MemberRow } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { useCrm, useEvents, useInsights } from "@/lib/queries";

export default function Overview() {
  const insights = useInsights();
  const [registering, setRegistering] = useState(false);
  return (
    <div className="space-y-10">
      <PageHeader
        title="Resumen"
        description="Los últimos 30 días de tu equipo."
        actions={
          <>
            <Button asChild variant="outline">
              <Link to="/app/arena" target="_blank">
                Abrir la Arena
              </Link>
            </Button>
            <Button onClick={() => setRegistering(true)}>
              <Plus />
              Registrar actividad
            </Button>
          </>
        }
      />
      <QueryView
        query={insights}
        loading={
          <div className="space-y-6" role="status" aria-label="Cargando">
            <Skeleton className="h-28 w-full" />
            <Skeleton className="h-72 w-full" />
            <Skeleton className="h-48 w-full" />
          </div>
        }
      >
        {(data) => (
          <>
            {data.events_30d === 0 && <FirstSteps data={data} onRegister={() => setRegistering(true)} />}
            <Figures data={data} />
            {data.events_30d > 0 && <ActivityChart daily={data.daily} />}
            <AtRisk people={data.at_risk} hasActivity={data.events_30d > 0 && data.player_count > 0} />
            {data.unmatched_30d > 0 && <Unmatched count={data.unmatched_30d} />}
          </>
        )}
      </QueryView>
      {registering && <ActivityDialog onClose={() => setRegistering(false)} />}
    </div>
  );
}

function FirstSteps({ data, onRegister }: { data: Insights; onRegister: () => void }) {
  const crm = useCrm();
  const steps = [
    {
      done: data.player_count > 0,
      title: "Agrega a tu equipo",
      text: "Con el mismo correo que usan en el CRM: así sabemos de quién es cada negocio.",
      action: <Link to="/app/admin/equipo">Agregar personas</Link>,
    },
    {
      done: !!crm.data?.some((connection) => connection.connected),
      title: "Conecta tu CRM",
      text: "HubSpot y Pipedrive se conectan pegando un token.",
      action: <Link to="/app/admin/integraciones">Conectar</Link>,
    },
  ];
  return (
    <section className="rounded-lg border bg-card p-5 sm:p-7">
      <h2 className="font-display text-2xl font-semibold">Para empezar</h2>
      <ol className="mt-4 divide-y">
        {steps.map((step) => (
          <li key={step.title} className="flex flex-wrap items-center justify-between gap-3 py-4">
            <div>
              <p className="flex items-center gap-2 font-semibold">
                {step.done && <Check className="size-4 text-success" aria-label="Hecho" />}
                {step.title}
              </p>
              <p className="text-sm text-muted-foreground">{step.text}</p>
            </div>
            {!step.done && (
              <Button asChild variant="outline">
                {step.action}
              </Button>
            )}
          </li>
        ))}
        <li className="flex flex-wrap items-center justify-between gap-3 py-4">
          <div>
            <p className="font-semibold">Registra un cierre de prueba</p>
            <p className="text-sm text-muted-foreground">Abre la Arena en otra pantalla y mira cómo se celebra.</p>
          </div>
          <Button variant="outline" onClick={onRegister}>
            Registrar
          </Button>
        </li>
      </ol>
    </section>
  );
}

function Figures({ data }: { data: Insights }) {
  const format = useFormat();
  return (
    <dl className="grid grid-cols-1 gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-2 xl:grid-cols-4">
      <Figure label="Vendido" value={format.money(data.amount_won_30d, true)}>
        <Change now={data.amount_won_30d} before={data.amount_won_prev_30d} />
      </Figure>
      <Figure label="Negocios ganados" value={format.number(data.deals_won_30d)}>
        <Change now={data.deals_won_30d} before={data.deals_won_prev_30d} />
      </Figure>
      <Figure label="Personas activas" value={`${data.active_players} de ${data.player_count}`}>
        Con al menos una actividad
      </Figure>
      <Figure label="Actividades recibidas" value={format.number(data.events_30d)}>
        Del CRM, la API y registros manuales
      </Figure>
    </dl>
  );
}

function Figure({ label, value, children }: { label: string; value: string; children: React.ReactNode }) {
  return (
    <div className="bg-card p-5">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="mt-1 font-display text-4xl font-bold leading-none">{value}</dd>
      <dd className="mt-2 text-sm text-muted-foreground">{children}</dd>
    </div>
  );
}

function Change({ now, before }: { now: number; before: number }) {
  if (!before) return <>Sin datos de los 30 días anteriores</>;
  const percent = Math.round(((now - before) / before) * 100);
  if (!percent) return <>Igual que los 30 días anteriores</>;
  const up = percent > 0;
  const Arrow = up ? ArrowUp : ArrowDown;
  return (
    <span className="inline-flex items-center gap-1">
      <Arrow className={`size-4 ${up ? "text-success" : "text-destructive"}`} aria-hidden />
      <span>
        <strong className="font-semibold text-foreground">
          {Math.abs(percent)} % {up ? "más" : "menos"}
        </strong>{" "}
        que los 30 días anteriores
      </span>
    </span>
  );
}

type Series = "events" | "xp";
const SERIES_LABEL: Record<Series, string> = { events: "Actividades", xp: "Puntos" };

function ActivityChart({ daily }: { daily: Insights["daily"] }) {
  const format = useFormat();
  const [series, setSeries] = useState<Series>("events");
  const weekday = (date: string) => format.date(date, { weekday: "long", day: "numeric", month: "long" });
  return (
    <section>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-2xl font-semibold">{SERIES_LABEL[series]} por día</h2>
        <Tabs value={series} onValueChange={(value) => setSeries(value as Series)}>
          <TabsList aria-label="Qué mostrar">
            <TabsTrigger value="events" aria-controls={undefined}>Actividades</TabsTrigger>
            <TabsTrigger value="xp" aria-controls={undefined}>Puntos</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>
      <div className="rounded-lg border bg-card p-4 sm:p-5">
        <div className="h-64" aria-hidden>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={daily} margin={{ top: 8, right: 0, bottom: 0, left: 0 }} barCategoryGap={2}>
              <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
              <XAxis
                dataKey="date"
                tickFormatter={(date: string) => format.date(date)}
                tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
                tickLine={false}
                axisLine={{ stroke: "hsl(var(--border))" }}
                minTickGap={28}
              />
              <YAxis
                width={44}
                allowDecimals={false}
                tickFormatter={(value: number) => format.number(value)}
                tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                cursor={{ fill: "hsl(var(--muted))" }}
                content={({ active, payload }) => {
                  const day = payload?.[0]?.payload as Insights["daily"][number] | undefined;
                  if (!active || !day) return null;
                  return (
                    <div className="rounded-md border bg-popover px-3 py-2 text-sm shadow-md">
                      <p className="text-muted-foreground">{weekday(day.date)}</p>
                      <p className="font-semibold">
                        {plural(day.events, "actividad", "actividades")}, {plural(day.xp, "punto", "puntos")}
                      </p>
                    </div>
                  );
                }}
              />
              <Bar dataKey={series} fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <details className="mt-3 text-sm">
          <summary className="w-fit cursor-pointer font-semibold text-primary">Ver como tabla</summary>
          <div className="mt-3 max-h-64 overflow-y-auto">
            <table className="w-full text-left tabular-nums">
              <thead className="text-muted-foreground">
                <tr>
                  <th className="py-1 font-medium">Día</th>
                  <th className="py-1 text-right font-medium">Actividades</th>
                  <th className="py-1 text-right font-medium">Puntos</th>
                </tr>
              </thead>
              <tbody>
                {[...daily].reverse().map((day) => (
                  <tr key={day.date} className="border-t">
                    <td className="py-1.5">{format.date(day.date, { weekday: "short", day: "numeric", month: "short" })}</td>
                    <td className="py-1.5 text-right">{format.number(day.events)}</td>
                    <td className="py-1.5 text-right">{format.number(day.xp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
    </section>
  );
}

function AtRisk({ people, hasActivity }: { people: MemberRow[]; hasActivity: boolean }) {
  const format = useFormat();
  if (!hasActivity) return null;
  return (
    <section>
      <h2 className="font-display text-2xl font-semibold">A quién ayudar esta semana</h2>
      <p className="mb-4 text-muted-foreground">Llevan tres días hábiles o más sin actividad.</p>
      {people.length ? (
        <ul className="divide-y rounded-lg border bg-card">
          {people.map((person) => (
            <li key={person.id} className="flex items-center justify-between gap-4 px-5 py-4">
              <div className="min-w-0">
                <p className="font-semibold">{person.name}</p>
                <p className="truncate text-sm text-muted-foreground">{person.email}</p>
              </div>
              <div className="flex shrink-0 items-center gap-3 text-right text-sm">
                <span>{person.last_active_on ? `Última vez: ${format.date(person.last_active_on)}` : "Sin actividad aún"}</span>
                {person.streak_days > 0 && <StreakFlame days={person.streak_days} active={false} size="sm" />}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState icon="flame" title="Todo el equipo está activo" description="Nadie lleva tres días hábiles sin actividad." />
      )}
    </section>
  );
}

/** Una fila por correo: lo que hay que resolver es la persona, no cada actividad. */
function groupByEmail(events: EventRow[]) {
  const groups = new Map<string, EventRow[]>();
  for (const event of events) groups.set(event.player_email, [...(groups.get(event.player_email) ?? []), event]);
  return [...groups].map(([email, items]) => ({ email, events: items }));
}

function Unmatched({ count }: { count: number }) {
  const format = useFormat();
  const query = useEvents("unmatched", 100);
  return (
    <section>
      <h2 className="font-display text-2xl font-semibold">Actividades sin dueño</h2>
      <p className="mb-4 max-w-[65ch] text-muted-foreground">
        {plural(count, "actividad llegó", "actividades llegaron")} con un correo que no está en tu equipo, así que nadie sumó
        puntos. Agrega a esa persona y sumarán las de los últimos 30 días.
      </p>
      <QueryView query={query} loading={<ListLoading rows={3} />}>
        {(events) => (
          <ul className="divide-y rounded-lg border bg-card">
            {groupByEmail(events).map(({ email, events: [latest, ...rest] }) => (
              <li key={email} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                <div className="min-w-0">
                  <p className="break-all font-semibold">{email || "Sin correo"}</p>
                  <p className="text-sm text-muted-foreground">
                    {[
                      plural(rest.length + 1, "actividad", "actividades"),
                      `la última: ${latest.title || eventLabel(latest.type)}`,
                      sourceLabel(latest.source),
                      format.date(latest.occurred_at),
                    ].join(" · ")}
                  </p>
                </div>
                {email && (
                  <Button asChild variant="outline" size="sm">
                    <Link to={`/app/admin/equipo?correo=${encodeURIComponent(email)}`}>Agregar persona</Link>
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </QueryView>
    </section>
  );
}
