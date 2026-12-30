import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link2, MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";

import { EmptyState, Jersey, PageHeader } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { CopyField } from "@/features/CopyField";
import { ColorField, SelectField, TEAM_COLORS, TextField } from "@/features/fields";
import { FormDialog } from "@/features/FormDialog";
import { ListLoading, QueryView } from "@/features/states";
import { ROLE_LABEL } from "@/features/vocabulary";
import { api, type MemberRow, type Role, type Team as TeamType } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { emailField, parseNumber, requiredText } from "@/lib/forms";
import { useAction, useMembers, useTeams } from "@/lib/queries";
import { useMe, useSession } from "@/lib/session";

type Open =
  | { kind: "member"; member: MemberRow | null; email?: string }
  | { kind: "invite"; name: string; isReset: boolean; url: string; expiresAt: string }
  | { kind: "adjust"; member: MemberRow }
  | { kind: "deactivate"; member: MemberRow }
  | { kind: "team"; team: TeamType | null }
  | { kind: "remove-team"; team: TeamType }
  | { kind: "org" };

export default function Team() {
  const { member: me, org } = useMe();
  const [params, setParams] = useSearchParams();
  const suggested = params.get("correo");
  const [open, setOpen] = useState<Open | null>(suggested ? { kind: "member", member: null, email: suggested } : null);
  const members = useMembers();
  const teams = useTeams();

  const close = () => {
    setOpen(null);
    // El correo sugerido ya cumplió su función: recargar no debe reabrir el formulario.
    if (params.has("correo")) setParams({}, { replace: true });
  };
  const invite = useAction((member: Pick<MemberRow, "id" | "name" | "has_account">) => api.members.invite(member.id), {
    onSuccess: ({ url, expires_at }, member) =>
      setOpen({ kind: "invite", name: member.name, isReset: member.has_account, url, expiresAt: expires_at }),
  });
  const reactivate = useAction((member: MemberRow) => api.members.update(member.id, { is_active: true }), {
    success: "Persona reactivada",
  });
  const add = (
    <Button onClick={() => setOpen({ kind: "member", member: null })}>
      <Plus />
      Agregar persona
    </Button>
  );

  return (
    <div className="space-y-10">
      <PageHeader title="Equipo" description="Quién juega, en qué equipo y con qué permisos." actions={add} />

      <section>
        <h2 className="mb-4 font-display text-2xl font-semibold">Personas</h2>
        <QueryView query={members} loading={<ListLoading rows={6} />}>
          {(rows) => (
            <ul className="divide-y rounded-lg border bg-card">
              {[...rows]
                .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name, "es"))
                .map((row) => (
                  <PersonRow
                    key={row.id}
                    row={row}
                    team={teams.data?.find((team) => team.id === row.team_id)}
                    isMe={row.id === me.id}
                    // Sólo Dirección toca a otra persona de Dirección.
                    locked={row.role === "owner" && me.role !== "owner"}
                    inviting={invite.isPending && invite.variables?.id === row.id}
                    onInvite={() => invite.mutate(row)}
                    onEdit={() => setOpen({ kind: "member", member: row })}
                    onAdjust={() => setOpen({ kind: "adjust", member: row })}
                    onDeactivate={() => setOpen({ kind: "deactivate", member: row })}
                    onReactivate={() => reactivate.mutate(row)}
                  />
                ))}
            </ul>
          )}
        </QueryView>
      </section>

      <section>
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="font-display text-2xl font-semibold">Equipos</h2>
          <Button variant="outline" onClick={() => setOpen({ kind: "team", team: null })}>
            <Plus />
            Crear equipo
          </Button>
        </div>
        <QueryView
          query={teams}
          loading={<ListLoading rows={2} />}
          empty={
            <EmptyState
              icon="users"
              title="Aún no hay equipos"
              description="Son opcionales. Sirven para las misiones de equipo y el ranking por equipos."
            />
          }
        >
          {(rows) => (
            <ul className="divide-y rounded-lg border bg-card">
              {rows.map((team) => (
                <li key={team.id} className="flex items-center gap-4 px-5 py-3">
                  <Jersey name={team.name} color={team.color} size={36} />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">{team.name}</p>
                    <p className="text-sm text-muted-foreground">{plural(team.member_count, "persona", "personas")}</p>
                  </div>
                  <div className="flex">
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Editar ${team.name}`}
                      onClick={() => setOpen({ kind: "team", team })}
                    >
                      <Pencil />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Eliminar ${team.name}`}
                      onClick={() => setOpen({ kind: "remove-team", team })}
                    >
                      <Trash2 />
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </QueryView>
      </section>

      {me.role === "owner" && (
        <section>
          <h2 className="mb-4 font-display text-2xl font-semibold">Empresa</h2>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card px-5 py-4">
            <div>
              <p className="font-semibold">{org.name}</p>
              <p className="text-sm text-muted-foreground">
                Montos en {org.currency}. El día empieza y termina según la hora de {zoneLabel(org.timezone)}.
              </p>
            </div>
            <Button variant="outline" onClick={() => setOpen({ kind: "org" })}>
              Editar
            </Button>
          </div>
        </section>
      )}

      {open?.kind === "member" && (
        <MemberDialog
          member={open.member}
          email={open.email}
          teams={teams.data ?? []}
          onClose={close}
          onCreated={(member) => {
            close();
            invite.mutate(member);
          }}
        />
      )}
      {open?.kind === "invite" && <InviteDialog {...open} onClose={close} />}
      {open?.kind === "adjust" && <AdjustDialog member={open.member} onClose={close} />}
      {open?.kind === "deactivate" && (
        <ConfirmDialog
          title={`¿Desactivar a ${open.member.name}?`}
          description="Sale del ranking y ya no puede entrar. Sus puntos se conservan y puedes reactivar a esta persona cuando quieras."
          confirmLabel="Desactivar"
          destructive
          success="Persona desactivada"
          action={() => api.members.update(open.member.id, { is_active: false })}
          onClose={close}
        />
      )}
      {open?.kind === "team" && <TeamDialog team={open.team} onClose={close} />}
      {open?.kind === "remove-team" && (
        <ConfirmDialog
          title={`¿Eliminar el equipo ${open.team.name}?`}
          description="Sus integrantes quedan sin equipo y conservan sus puntos. Las misiones creadas sólo para este equipo también se eliminan."
          confirmLabel="Eliminar equipo"
          destructive
          success="Equipo eliminado"
          action={() => api.teams.remove(open.team.id)}
          onClose={close}
        />
      )}
      {open?.kind === "org" && <OrgDialog onClose={close} />}
    </div>
  );
}

interface PersonRowProps {
  row: MemberRow;
  team: TeamType | undefined;
  isMe: boolean;
  locked: boolean;
  inviting: boolean;
  onInvite: () => void;
  onEdit: () => void;
  onAdjust: () => void;
  onDeactivate: () => void;
  onReactivate: () => void;
}

function PersonRow({ row, team, isMe, locked, inviting, ...on }: PersonRowProps) {
  const format = useFormat();
  return (
    <li className={`flex items-center gap-3 px-4 py-3 sm:gap-4 sm:px-5 ${row.is_active ? "" : "bg-muted/60"}`}>
      <Jersey name={row.name} color={team?.color} size={40} />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">
          {row.name}
          {isMe && <span className="font-normal text-muted-foreground"> (tú)</span>}
        </p>
        <p className="truncate text-sm text-muted-foreground">{row.email}</p>
        <p className="text-sm text-muted-foreground">
          {[ROLE_LABEL[row.role], team?.name, !row.is_active ? "Inactiva" : !row.has_account && "Sin cuenta todavía"]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <p className="hidden text-right sm:block">
        <span className="font-display text-xl font-bold tabular-nums">{format.number(row.xp)}</span>
        <span className="block text-sm text-muted-foreground">puntos</span>
      </p>
      {row.is_active && !row.has_account && !locked && (
        <Button variant="outline" size="sm" onClick={on.onInvite} disabled={inviting} aria-label={`Invitar a ${row.name}`}>
          <Link2 />
          <span className="hidden sm:inline">Invitar</span>
        </Button>
      )}
      {locked ? (
        <span className="w-10" />
      ) : (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" aria-label={`Más acciones para ${row.name}`}>
              <MoreHorizontal />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={on.onEdit}>Editar datos</DropdownMenuItem>
            {row.is_active && <DropdownMenuItem onSelect={on.onAdjust}>Ajustar puntos</DropdownMenuItem>}
            {row.is_active && row.has_account && !isMe && (
              <DropdownMenuItem onSelect={on.onInvite}>Enlace para restablecer contraseña</DropdownMenuItem>
            )}
            {!isMe && (
              <>
                <DropdownMenuSeparator />
                {row.is_active ? (
                  <DropdownMenuItem onSelect={on.onDeactivate}>Desactivar</DropdownMenuItem>
                ) : (
                  <DropdownMenuItem onSelect={on.onReactivate}>Reactivar</DropdownMenuItem>
                )}
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </li>
  );
}

const NO_TEAM = "none";
const memberSchema = z.object({
  name: requiredText("Escribe el nombre", 120),
  email: emailField,
  role: z.enum(["owner", "manager", "player"]),
  team_id: z.string(),
});

interface MemberDialogProps {
  member: MemberRow | null;
  email?: string;
  teams: TeamType[];
  onClose: () => void;
  onCreated: (member: MemberRow) => void;
}

function MemberDialog({ member, email, teams, onClose, onCreated }: MemberDialogProps) {
  const me = useMe().member;
  const { refresh } = useSession();
  const form = useForm<z.infer<typeof memberSchema>>({
    resolver: zodResolver(memberSchema),
    defaultValues: {
      name: member?.name ?? "",
      email: member?.email ?? email ?? "",
      role: member?.role ?? "player",
      team_id: member?.team_id ?? NO_TEAM,
    },
  });
  const roles: Role[] = me.role === "owner" ? ["player", "manager", "owner"] : ["player", "manager"];
  return (
    <FormDialog
      title={member ? `Editar a ${member.name}` : "Agregar persona"}
      description={member ? undefined : "Después te damos un enlace para que cree su cuenta."}
      form={form}
      submitLabel={member ? "Guardar" : "Agregar"}
      success={member ? "Cambios guardados" : undefined}
      onClose={onClose}
      action={(values) => {
        const body = { ...values, team_id: values.team_id === NO_TEAM ? null : values.team_id };
        return member ? api.members.update(member.id, body) : api.members.create(body);
      }}
      onDone={(saved) => {
        if (!member) return onCreated(saved);
        onClose();
        // Mi propio nombre o rol también viven en la sesión.
        if (saved.id === me.id) void refresh();
      }}
    >
      <TextField control={form.control} name="name" label="Nombre y apellido" />
      <TextField
        control={form.control}
        name="email"
        label="Correo"
        type="email"
        hint="Debe ser el mismo que usa en el CRM."
      />
      <SelectField
        control={form.control}
        name="role"
        label="Rol"
        options={roles.map((value) => ({ value, label: ROLE_LABEL[value] }))}
        hint="Vendedor sólo juega. Líder además maneja equipo, reglas, misiones y premios. Dirección, también las integraciones."
      />
      <SelectField
        control={form.control}
        name="team_id"
        label="Equipo"
        options={[{ value: NO_TEAM, label: "Sin equipo" }, ...teams.map((team) => ({ value: team.id, label: team.name }))]}
      />
    </FormDialog>
  );
}

interface InviteDialogProps {
  name: string;
  /** Ya tenía cuenta: el enlace es para cambiar la contraseña. */
  isReset: boolean;
  url: string;
  expiresAt: string;
  onClose: () => void;
}

function InviteDialog({ name, isReset, url, expiresAt, onClose }: InviteDialogProps) {
  const format = useFormat();
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{isReset ? `Contraseña nueva para ${name}` : `Invita a ${name}`}</DialogTitle>
          <DialogDescription>
            Envíale este enlace por WhatsApp o correo para que {isReset ? "ponga una nueva" : "cree su"}{" "}
            contraseña. Sirve una sola vez y, si generas otro, éste deja de funcionar. Vence el{" "}
            {format.date(expiresAt, { day: "numeric", month: "long", hour: "numeric", minute: "2-digit" })}
          </DialogDescription>
        </DialogHeader>
        <CopyField label={isReset ? "Enlace para restablecer contraseña" : "Enlace de invitación"} value={url} />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Listo
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const adjustSchema = z.object({
  direction: z.enum(["add", "subtract"]),
  points: z.string().transform((text, ctx) => {
    const value = parseNumber(text);
    if (value && Number.isInteger(value) && value > 0 && value <= 1_000_000) return value;
    ctx.addIssue({ code: z.ZodIssueCode.custom, message: "Escribe un número entre 1 y 1.000.000" });
    return z.NEVER;
  }),
  reason: requiredText("Cuéntale al equipo por qué", 240),
});

function AdjustDialog({ member, onClose }: { member: MemberRow; onClose: () => void }) {
  const format = useFormat();
  const form = useForm<z.input<typeof adjustSchema>, unknown, z.output<typeof adjustSchema>>({
    resolver: zodResolver(adjustSchema),
    defaultValues: { direction: "add", points: "", reason: "" },
  });
  return (
    <FormDialog
      title={`Ajustar puntos de ${member.name}`}
      description={`Hoy tiene ${plural(member.xp, "punto", "puntos")} y ${plural(member.coins, "moneda", "monedas")}. El ajuste mueve ambos y nunca los deja por debajo de cero.`}
      form={form}
      submitLabel="Aplicar ajuste"
      success={`Puntos de ${member.name} ajustados`}
      onClose={onClose}
      action={({ direction, points, reason }) =>
        api.admin.adjust(member.id, { points: direction === "add" ? points : -points, reason })
      }
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <SelectField
          control={form.control}
          name="direction"
          label="Ajuste"
          options={[
            { value: "add", label: "Sumar" },
            { value: "subtract", label: "Restar" },
          ]}
        />
        <TextField control={form.control} name="points" label="Puntos" numeric placeholder={format.number(100)} />
      </div>
      <TextField
        control={form.control}
        name="reason"
        label="Motivo"
        placeholder="Se reabrió un negocio"
        hint="Si sumas puntos, el equipo lo ve en su actividad."
      />
    </FormDialog>
  );
}

const teamSchema = z.object({ name: requiredText("Ponle un nombre", 80), color: z.string() });

function TeamDialog({ team, onClose }: { team: TeamType | null; onClose: () => void }) {
  const form = useForm<z.infer<typeof teamSchema>>({
    resolver: zodResolver(teamSchema),
    defaultValues: { name: team?.name ?? "", color: team?.color ?? TEAM_COLORS[0].value },
  });
  const { name, color } = form.watch();
  return (
    <FormDialog
      title={team ? "Editar equipo" : "Crear equipo"}
      form={form}
      submitLabel={team ? "Guardar" : "Crear equipo"}
      success={team ? "Equipo guardado" : "Equipo creado"}
      onClose={onClose}
      action={(values) => (team ? api.teams.update(team.id, values) : api.teams.create(values))}
    >
      <div className="flex justify-center">
        <Jersey name={name || "Equipo"} color={color} size={96} />
      </div>
      <TextField control={form.control} name="name" label="Nombre" placeholder="Zona norte" />
      <ColorField control={form.control} name="color" label="Color de la camiseta" />
    </FormDialog>
  );
}

const ZONES: Record<string, string> = {
  "America/Bogota": "Bogotá",
  "America/Lima": "Lima",
  "America/Guayaquil": "Quito",
  "America/Mexico_City": "Ciudad de México",
  "America/Santiago": "Santiago",
  "America/Argentina/Buenos_Aires": "Buenos Aires",
  "America/Montevideo": "Montevideo",
  "America/La_Paz": "La Paz",
  "America/Asuncion": "Asunción",
  "America/Panama": "Panamá",
  "America/Costa_Rica": "San José",
  "America/Guatemala": "Guatemala",
  "America/Santo_Domingo": "Santo Domingo",
  "America/Sao_Paulo": "São Paulo",
  "Europe/Madrid": "Madrid",
};
const CURRENCIES: Record<string, string> = {
  COP: "Peso colombiano",
  MXN: "Peso mexicano",
  USD: "Dólar",
  PEN: "Sol peruano",
  CLP: "Peso chileno",
  ARS: "Peso argentino",
  UYU: "Peso uruguayo",
  BOB: "Boliviano",
  PYG: "Guaraní",
  CRC: "Colón costarricense",
  GTQ: "Quetzal",
  DOP: "Peso dominicano",
  BRL: "Real",
  EUR: "Euro",
};
const zoneLabel = (zone: string) => ZONES[zone] ?? zone;
/** Las opciones conocidas más la vigente, si la empresa ya usa otra. */
const optionsWith = (known: Record<string, string>, current: string) =>
  Object.entries(current in known ? known : { [current]: current, ...known }).map(([value, label]) => ({ value, label }));

const orgSchema = z.object({ name: requiredText("Escribe el nombre", 120), timezone: z.string(), currency: z.string() });

function OrgDialog({ onClose }: { onClose: () => void }) {
  const { org } = useMe();
  const { refresh } = useSession();
  const form = useForm<z.infer<typeof orgSchema>>({
    resolver: zodResolver(orgSchema),
    defaultValues: { name: org.name, timezone: org.timezone, currency: org.currency },
  });
  const currency = form.watch("currency");
  return (
    <FormDialog
      title="Editar empresa"
      form={form}
      success="Empresa actualizada"
      onClose={onClose}
      action={(values) => api.org.update(values)}
      onDone={() => {
        onClose();
        void refresh();
      }}
    >
      <TextField control={form.control} name="name" label="Nombre" />
      <SelectField control={form.control} name="timezone" label="Hora de" options={optionsWith(ZONES, org.timezone)} />
      <SelectField
        control={form.control}
        name="currency"
        label="Moneda"
        options={optionsWith(CURRENCIES, org.currency)}
        hint={
          currency !== org.currency
            ? "Los montos ya guardados no se convierten. Revisa después las reglas que dan puntos por monto."
            : undefined
        }
      />
    </FormDialog>
  );
}
