import { useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState, Jersey, PageHeader, Points } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ListLoading, QueryView } from "@/features/states";
import type { LeaderboardRow, Period, TeamLeaderboardRow } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { useLeaderboard, useTeamLeaderboard, useTeams } from "@/lib/queries";

const PERIODS: { value: Period; label: string }[] = [
  { value: "week", label: "Semana" },
  { value: "month", label: "Mes" },
  { value: "all", label: "Histórico" },
];
const ALL_TEAMS = "all";
const NO_TEAM_COLOR = "#4F6B6C";

export default function Ranking() {
  const [period, setPeriod] = useState<Period>("week");
  const [view, setView] = useState<"people" | "teams">("people");
  const [team, setTeam] = useState(ALL_TEAMS);
  const teams = useTeams();

  return (
    <div className="space-y-8">
      <PageHeader
        title="Ranking"
        description="Se ordena por puntos ganados en el periodo."
        actions={
          <Button asChild variant="outline">
            <Link to="/app/arena">Abrir la Arena</Link>
          </Button>
        }
      />
      <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
        <Tabs value={period} onValueChange={(value) => setPeriod(value as Period)}>
          <TabsList aria-label="Periodo">
            {PERIODS.map(({ value, label }) => (
              <TabsTrigger key={value} value={value} aria-controls={undefined}>
                {label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <Tabs value={view} onValueChange={(value) => setView(value as "people" | "teams")}>
          <TabsList aria-label="Ver por">
            <TabsTrigger value="people" aria-controls={undefined}>Personas</TabsTrigger>
            <TabsTrigger value="teams" aria-controls={undefined}>Equipos</TabsTrigger>
          </TabsList>
        </Tabs>
        {view === "people" && !!teams.data?.length && (
          <Select value={team} onValueChange={setTeam}>
            <SelectTrigger className="w-full sm:w-52" aria-label="Filtrar por equipo">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL_TEAMS}>Todos los equipos</SelectItem>
              {teams.data.map((item) => (
                <SelectItem key={item.id} value={item.id}>
                  {item.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
      </div>
      {view === "people" ? (
        <People period={period} teamId={team === ALL_TEAMS ? null : team} />
      ) : (
        <Teams period={period} />
      )}
    </div>
  );
}

function NobodyYet() {
  return (
    <EmptyState
      icon="trophy"
      title="Nadie ha sumado en este periodo"
      description="El primer registro de una actividad abre la tabla. Prueba con otro periodo para ver cómo iba."
    />
  );
}

function People({ period, teamId }: { period: Period; teamId: string | null }) {
  const query = useLeaderboard(period, teamId);
  return (
    <QueryView
      query={query}
      empty={<NobodyYet />}
      loading={
        <div className="space-y-6">
          <Skeleton className="h-64 w-full" />
          <ListLoading rows={6} />
        </div>
      }
    >
      {(rows) =>
        rows.some((row) => row.xp > 0) ? (
          <div className="space-y-8">
            <Podium rows={rows.slice(0, 3)} />
            {rows.length > 3 && <PeopleTable rows={rows.slice(3)} />}
          </div>
        ) : (
          <NobodyYet />
        )
      }
    </QueryView>
  );
}

const STEP = ["h-24 bg-mango text-foreground", "h-16 bg-primary text-primary-foreground", "h-12 bg-primary text-primary-foreground"];
/** En pantalla el primero va al centro; en el documento, los puestos van en orden. */
const PLACE = ["order-2", "order-1", "order-3"];

function Podium({ rows }: { rows: LeaderboardRow[] }) {
  const format = useFormat();
  return (
    <ol className="mx-auto grid max-w-3xl grid-cols-3 items-end gap-2 sm:gap-4">
      {rows.map((row, index) => (
        <li key={row.player.id} className={`flex min-w-0 flex-col items-center text-center ${PLACE[index]}`}>
          <Jersey
            name={row.player.name}
            color={row.player.team_color ?? NO_TEAM_COLOR}
            number={row.rank}
            size={index === 0 ? 96 : 72}
          />
          <p className="mt-2 line-clamp-2 w-full break-words font-semibold leading-tight">
            {row.player.name}
            {row.is_me && <span className="block text-sm font-medium text-muted-foreground">Eres tú</span>}
          </p>
          <div className="my-2">
            <Points value={row.xp} kind="xp" size="md" />
          </div>
          {row.deals_won > 0 && (
            <p className="mb-2 hidden text-sm text-muted-foreground sm:block">
              {plural(row.deals_won, "negocio", "negocios")}, {format.money(row.amount_won, true)}
            </p>
          )}
          <div
            className={`flex w-full items-center justify-center rounded-t-md font-display text-4xl font-bold ${STEP[index]}`}
          >
            {row.rank}
          </div>
        </li>
      ))}
    </ol>
  );
}

function PeopleTable({ rows }: { rows: LeaderboardRow[] }) {
  const format = useFormat();
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-14">Puesto</TableHead>
            <TableHead>Persona</TableHead>
            <TableHead className="hidden text-right md:table-cell">Racha</TableHead>
            <TableHead className="hidden text-right sm:table-cell">Negocios</TableHead>
            <TableHead className="hidden text-right md:table-cell">Vendido</TableHead>
            <TableHead className="text-right">Puntos</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.player.id} className={row.is_me ? "bg-mango/20 hover:bg-mango/25" : undefined}>
              <TableCell className="font-display text-xl font-semibold tabular-nums">{row.rank}</TableCell>
              <TableCell>
                <p className="font-semibold">
                  {row.player.name}
                  {row.is_me && <span className="font-normal text-muted-foreground"> (tú)</span>}
                </p>
                <TeamTag name={row.player.team_name} color={row.player.team_color} />
              </TableCell>
              <TableCell className="hidden text-right tabular-nums md:table-cell">
                {plural(row.streak_days, "día", "días")}
              </TableCell>
              <TableCell className="hidden text-right tabular-nums sm:table-cell">{row.deals_won}</TableCell>
              <TableCell className="hidden text-right tabular-nums md:table-cell">{format.money(row.amount_won, true)}</TableCell>
              <TableCell className="text-right font-display text-xl font-semibold tabular-nums">
                {format.number(row.xp)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function TeamTag({ name, color }: { name: string | null; color: string | null }) {
  if (!name) return null;
  return (
    <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
      <span className="size-2.5 rounded-sm" style={{ backgroundColor: color ?? NO_TEAM_COLOR }} aria-hidden />
      {name}
    </span>
  );
}

function Teams({ period }: { period: Period }) {
  const query = useTeamLeaderboard(period);
  return (
    <QueryView
      query={query}
      empty={
        <EmptyState
          icon="users"
          title="Aún no hay equipos"
          description="Cuando la gerencia arme los equipos, competirán aquí."
        />
      }
    >
      {(rows) => (rows.some((row) => row.xp > 0) ? <TeamBars rows={rows} /> : <NobodyYet />)}
    </QueryView>
  );
}

function TeamBars({ rows }: { rows: TeamLeaderboardRow[] }) {
  const format = useFormat();
  const top = Math.max(...rows.map((row) => row.xp));
  return (
    <ol className="space-y-6 rounded-lg border bg-card p-5 sm:p-7">
      {rows.map((row) => (
        <li key={row.team.id} className="grid grid-cols-[2.5rem_1fr] items-center gap-x-3">
          <span className="font-display text-4xl font-bold tabular-nums">{row.rank}</span>
          <div>
            <div className="flex items-baseline justify-between gap-3">
              <h2 className="font-display text-2xl font-semibold">{row.team.name}</h2>
              <span className="font-display text-2xl font-semibold tabular-nums">{format.number(row.xp)}</span>
            </div>
            <div className="my-1.5 h-3 rounded-[4px] bg-muted">
              <div
                className="h-full rounded-[4px]"
                style={{ width: `${Math.max(1, (row.xp / top) * 100)}%`, backgroundColor: row.team.color }}
              />
            </div>
            <p className="text-sm text-muted-foreground">
              {plural(row.team.member_count, "persona", "personas")}, {format.number(row.xp_per_member)} puntos por persona
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}
