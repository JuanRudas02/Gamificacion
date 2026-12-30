import { useState, type ReactNode } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Plus } from "lucide-react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";

import { EmptyState, Icon, PageHeader, Points, Sticker } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { SelectField, SwitchField, TextAreaField, TextField } from "@/features/fields";
import { FormDialog } from "@/features/FormDialog";
import {
  ActivityFields,
  activityDefaults,
  activityShape,
  activityType,
  checkActivity,
  metricOptions,
  needsActivity,
  TARGET_LABEL,
} from "@/features/GoalFields";
import { BADGE_ICONS, IconField, REWARD_ICONS } from "@/features/IconField";
import { RedemptionStatus } from "@/features/RedemptionStatus";
import { AdminRow } from "@/features/RowActions";
import { QueryView } from "@/features/states";
import { describeGoal, RARITY_LABEL } from "@/features/vocabulary";
import {
  api,
  type Badge,
  type BadgeInput,
  type Challenge,
  type ChallengeInput,
  type Redemption,
  type Reward,
  type RewardInput,
} from "@/lib/api";
import { dayInZone, plural, useFormat, zonedDayBoundary } from "@/lib/format";
import { numberText, optionalNumber, optionalText, requiredNumber, requiredText } from "@/lib/forms";
import { useAdminRedemptions, useAdminRewards, useBadges, useChallenges, useTeams } from "@/lib/queries";

const TABS = ["misiones", "laminas", "premios", "canjes"] as const;
type Tab = (typeof TABS)[number];

export default function Game() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab") as Tab | null;
  const tab = requested && TABS.includes(requested) ? requested : "misiones";
  const pending = useAdminRedemptions("pending").data?.length ?? 0;
  return (
    <div className="space-y-6">
      <PageHeader title="Juego" description="Lo que tu equipo persigue y lo que gana al lograrlo." />
      <Tabs value={tab} onValueChange={(value) => setParams({ tab: value }, { replace: true })}>
        <div className="no-scrollbar -mx-1 overflow-x-auto px-1 pb-1">
          <TabsList>
            <TabsTrigger value="misiones">Misiones</TabsTrigger>
            <TabsTrigger value="laminas">Láminas</TabsTrigger>
            <TabsTrigger value="premios">Premios</TabsTrigger>
            <TabsTrigger value="canjes">
              Canjes
              {pending > 0 && (
                <span className="ml-2 rounded bg-mango px-1.5 text-xs font-bold text-mango-foreground">
                  {pending}
                  <span className="sr-only"> por entregar</span>
                </span>
              )}
            </TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="misiones" className="mt-6">
          <Challenges />
        </TabsContent>
        <TabsContent value="laminas" className="mt-6">
          <Badges />
        </TabsContent>
        <TabsContent value="premios" className="mt-6">
          <Rewards />
        </TabsContent>
        <TabsContent value="canjes" className="mt-6">
          <Redemptions />
        </TabsContent>
      </Tabs>
    </div>
  );
}

/** Qué hay abierto en una sección: crear, editar o eliminar. */
type Open<T> = { edit: T | null } | { remove: T } | null;

function SectionHead({ text, action }: { text: string; action: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <p className="max-w-[60ch] text-muted-foreground">{text}</p>
      {action}
    </div>
  );
}

const List = ({ children }: { children: ReactNode }) => <ul className="divide-y rounded-lg border bg-card">{children}</ul>;
const facts = (...items: (string | false | null | undefined)[]) => items.filter(Boolean).join(" · ");

/* ---------- Misiones ---------- */

const CHALLENGE_STATUS: Record<Challenge["status"], string> = {
  active: "En juego",
  upcoming: "Programada",
  ended: "Terminada",
};

function Challenges() {
  const format = useFormat();
  const query = useChallenges();
  const [open, setOpen] = useState<Open<Challenge>>(null);
  const create = (
    <Button onClick={() => setOpen({ edit: null })}>
      <Plus />
      Crear misión
    </Button>
  );
  return (
    <>
      <SectionHead text="Metas con fecha límite, para cada persona o para todo un equipo." action={create} />
      <QueryView
        query={query}
        empty={
          <EmptyState
            icon="target"
            title="Aún no hay misiones"
            description="Empieza con una corta: cinco reuniones agendadas en la semana."
            action={create}
          />
        }
      >
        {(items) => (
          <List>
            {items.map((item) => (
              <AdminRow
                key={item.id}
                name={item.title}
                onEdit={() => setOpen({ edit: item })}
                onRemove={() => setOpen({ remove: item })}
              >
                <h2 className="font-sans text-base font-semibold">{item.title}</h2>
                <p className="text-sm">
                  {describeGoal(item.metric, item.event_type, item.target, format.currency)}. Premio:{" "}
                  {plural(item.reward_points, "punto", "puntos")}
                </p>
                <p className="text-sm text-muted-foreground">
                  {facts(
                    CHALLENGE_STATUS[item.status],
                    `${format.date(item.starts_at)} al ${format.date(item.ends_at)}`,
                    item.scope === "team" ? "Suma el equipo" : "Cada persona",
                    item.team_name,
                    item.completed_count > 0 && plural(item.completed_count, "persona la cumplió", "personas la cumplieron"),
                  )}
                </p>
              </AdminRow>
            ))}
          </List>
        )}
      </QueryView>
      {open && "edit" in open && <ChallengeDialog challenge={open.edit} onClose={() => setOpen(null)} />}
      {open && "remove" in open && (
        <ConfirmDialog
          title={`¿Eliminar “${open.remove.title}”?`}
          description="Deja de verse para todos. Los puntos que ya repartió se conservan."
          confirmLabel="Eliminar misión"
          destructive
          success="Misión eliminada"
          action={() => api.admin.challenges.remove(open.remove.id)}
          onClose={() => setOpen(null)}
        />
      )}
    </>
  );
}

const ALL = "all";
const challengeSchema = z
  .object({
    ...activityShape,
    title: requiredText("Ponle un título", 120),
    description: optionalText(400),
    scope: z.enum(["individual", "team"]),
    team_id: z.string(),
    metric: z.enum(["xp", "event_count", "event_amount"]),
    target: requiredNumber({ min: 1, max: 9_999_999_999_999 }),
    reward_points: requiredNumber({ min: 1, max: 1_000_000 }),
    starts_on: z.string().min(1, "Elige cuándo empieza"),
    ends_on: z.string().min(1, "Elige cuándo termina"),
  })
  .superRefine((values, ctx) => needsActivity(values.metric) && checkActivity(values, ctx))
  .refine((values) => !values.starts_on || !values.ends_on || values.ends_on >= values.starts_on, {
    path: ["ends_on"],
    message: "Debe terminar el mismo día que empieza o después",
  });

function ChallengeDialog({ challenge, onClose }: { challenge: Challenge | null; onClose: () => void }) {
  const { currency, timeZone } = useFormat();
  const teams = useTeams();
  const day = (offset: number) => dayInZone(new Date(Date.now() + offset * 86_400_000), timeZone);
  const form = useForm<z.input<typeof challengeSchema>, unknown, z.output<typeof challengeSchema>>({
    resolver: zodResolver(challengeSchema),
    defaultValues: {
      ...activityDefaults(challenge?.event_type || "meeting.booked"),
      title: challenge?.title ?? "",
      description: challenge?.description ?? "",
      scope: challenge?.scope ?? "individual",
      team_id: challenge?.team_id ?? ALL,
      metric: challenge && challenge.metric !== "streak" ? challenge.metric : "event_count",
      target: numberText(challenge?.target),
      reward_points: numberText(challenge?.reward_points ?? 100),
      starts_on: challenge ? dayInZone(new Date(challenge.starts_at), timeZone) : day(0),
      ends_on: challenge ? dayInZone(new Date(challenge.ends_at), timeZone) : day(6),
    },
  });
  const { metric, activity, scope } = form.watch();
  return (
    <FormDialog
      title={challenge ? "Editar misión" : "Crear misión"}
      form={form}
      submitLabel={challenge ? "Guardar" : "Crear misión"}
      success={challenge ? "Misión guardada" : "Misión creada"}
      onClose={onClose}
      action={(values) => {
        const body: ChallengeInput = {
          title: values.title,
          description: values.description,
          scope: values.scope,
          team_id: values.team_id === ALL ? null : values.team_id,
          metric: values.metric,
          event_type: needsActivity(values.metric) ? activityType(values) : "",
          target: values.target,
          reward_points: values.reward_points,
          starts_at: zonedDayBoundary(values.starts_on, timeZone, "start"),
          ends_at: zonedDayBoundary(values.ends_on, timeZone, "end"),
        };
        return challenge ? api.admin.challenges.update(challenge.id, body) : api.admin.challenges.create(body);
      }}
    >
      <TextField control={form.control} name="title" label="Título" placeholder="Semana de reuniones" />
      <TextAreaField control={form.control} name="description" label="Descripción" placeholder="Opcional" />
      <SelectField
        control={form.control}
        name="scope"
        label="¿Quién la cumple?"
        options={[
          { value: "individual", label: "Cada persona por su cuenta" },
          { value: "team", label: "Un equipo, sumando entre todos" },
        ]}
        hint={scope === "team" ? "Al cumplirla, cada integrante recibe los puntos." : undefined}
      />
      <SelectField
        control={form.control}
        name="team_id"
        label="¿Para qué equipo?"
        options={[
          { value: ALL, label: "Todos los equipos" },
          ...(teams.data ?? []).map((team) => ({ value: team.id, label: team.name })),
        ]}
      />
      <SelectField
        control={form.control}
        name="metric"
        label="¿Qué se mide?"
        options={metricOptions(["event_count", "event_amount", "xp"])}
      />
      {needsActivity(metric) && <ActivityFields control={form.control} activity={activity} />}
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField
          control={form.control}
          name="target"
          label={TARGET_LABEL[metric]}
          numeric
          suffix={metric === "event_amount" ? currency : undefined}
        />
        <TextField control={form.control} name="reward_points" label="Puntos de premio" numeric />
        <TextField control={form.control} name="starts_on" label="Empieza" type="date" />
        <TextField control={form.control} name="ends_on" label="Termina" type="date" hint="Hasta el final de ese día." />
      </div>
    </FormDialog>
  );
}

/* ---------- Láminas ---------- */

function Badges() {
  const { currency } = useFormat();
  const query = useBadges();
  const [open, setOpen] = useState<Open<Badge>>(null);
  const create = (
    <Button onClick={() => setOpen({ edit: null })}>
      <Plus />
      Crear lámina
    </Button>
  );
  return (
    <>
      <SectionHead text="Logros que se ganan una sola vez y quedan en el álbum." action={create} />
      <QueryView
        query={query}
        empty={
          <EmptyState
            icon="star"
            title="El álbum está vacío"
            description="Crea una lámina fácil, como el primer negocio ganado, y una difícil."
            action={create}
          />
        }
      >
        {(items) => (
          <List>
            {items.map((item) => (
              <AdminRow
                key={item.id}
                name={item.name}
                onEdit={() => setOpen({ edit: item })}
                onRemove={() => setOpen({ remove: item })}
              >
                <div className="flex items-center gap-4">
                  <Sticker badge={asEarned(item)} size="sm" className="!w-14" />
                  <div className="min-w-0">
                    <h2 className="font-sans text-base font-semibold">{item.name}</h2>
                    <p className="text-sm">{describeGoal(item.metric, item.event_type, item.threshold, currency)}</p>
                    <p className="text-sm text-muted-foreground">
                      {facts(
                        RARITY_LABEL[item.rarity],
                        item.bonus_points > 0 && `+${plural(item.bonus_points, "punto", "puntos")}`,
                        item.earned_count ? plural(item.earned_count, "persona la tiene", "personas la tienen") : "Nadie la tiene aún",
                        !item.is_active && "Oculta",
                      )}
                    </p>
                  </div>
                </div>
              </AdminRow>
            ))}
          </List>
        )}
      </QueryView>
      {open && "edit" in open && <BadgeDialog badge={open.edit} onClose={() => setOpen(null)} />}
      {open && "remove" in open && (
        <ConfirmDialog
          title={`¿Eliminar “${open.remove.name}”?`}
          description="También desaparece del álbum de quienes ya la ganaron. Si sólo quieres que nadie más la gane, edítala y desactívala."
          confirmLabel="Eliminar lámina"
          destructive
          success="Lámina eliminada"
          action={() => api.admin.badges.remove(open.remove.id)}
          onClose={() => setOpen(null)}
        />
      )}
    </>
  );
}

/** En administración la lámina se ve como quedará en el álbum, la tenga o no quien administra. */
const asEarned = <T extends object>(badge: T) => ({ ...badge, earned_at: new Date(0).toISOString(), progress: 1 });

const badgeSchema = z
  .object({
    ...activityShape,
    name: requiredText("Ponle un nombre", 80),
    description: optionalText(240),
    icon: z.string(),
    rarity: z.enum(["common", "rare", "legendary"]),
    metric: z.enum(["xp", "event_count", "event_amount", "streak"]),
    threshold: requiredNumber({ min: 1, max: 9_999_999_999_999 }),
    bonus_points: optionalNumber({ max: 1_000_000 }),
    is_active: z.boolean(),
  })
  .superRefine((values, ctx) => needsActivity(values.metric) && checkActivity(values, ctx));

function BadgeDialog({ badge, onClose }: { badge: Badge | null; onClose: () => void }) {
  const { currency } = useFormat();
  const form = useForm<z.input<typeof badgeSchema>, unknown, z.output<typeof badgeSchema>>({
    resolver: zodResolver(badgeSchema),
    defaultValues: {
      ...activityDefaults(badge?.event_type || "deal.won"),
      name: badge?.name ?? "",
      description: badge?.description ?? "",
      icon: badge?.icon ?? "trophy",
      rarity: badge?.rarity ?? "common",
      metric: badge?.metric ?? "event_count",
      threshold: numberText(badge?.threshold),
      bonus_points: numberText(badge?.bonus_points),
      is_active: badge?.is_active ?? true,
    },
  });
  const values = form.watch();
  const preview = asEarned({
    name: values.name || "Nombre",
    icon: values.icon,
    rarity: values.rarity,
    metric: values.metric,
    bonus_points: Number(values.bonus_points) || 0,
  });
  return (
    <FormDialog
      title={badge ? "Editar lámina" : "Crear lámina"}
      form={form}
      submitLabel={badge ? "Guardar" : "Crear lámina"}
      success={badge ? "Lámina guardada" : "Lámina creada"}
      onClose={onClose}
      action={(output) => {
        const body: BadgeInput = {
          name: output.name,
          description: output.description,
          icon: output.icon,
          rarity: output.rarity,
          metric: output.metric,
          event_type: needsActivity(output.metric) ? activityType(output) : "",
          threshold: output.threshold,
          bonus_points: output.bonus_points ?? 0,
          is_active: output.is_active,
        };
        return badge ? api.admin.badges.update(badge.id, body) : api.admin.badges.create(body);
      }}
    >
      <div className="flex justify-center rounded-md bg-muted py-5">
        <Sticker badge={preview} size="md" />
      </div>
      <TextField control={form.control} name="name" label="Nombre" placeholder="Primer cierre" />
      <TextAreaField control={form.control} name="description" label="Descripción" placeholder="Opcional" />
      <IconField control={form.control} name="icon" icons={BADGE_ICONS} />
      <SelectField
        control={form.control}
        name="rarity"
        label="Rareza"
        options={(["common", "rare", "legendary"] as const).map((value) => ({ value, label: RARITY_LABEL[value] }))}
      />
      <SelectField
        control={form.control}
        name="metric"
        label="¿Qué se mide?"
        options={metricOptions(["event_count", "event_amount", "xp", "streak"])}
      />
      {needsActivity(values.metric) && <ActivityFields control={form.control} activity={values.activity} />}
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField
          control={form.control}
          name="threshold"
          label={TARGET_LABEL[values.metric]}
          numeric
          suffix={values.metric === "event_amount" ? currency : undefined}
        />
        <TextField control={form.control} name="bonus_points" label="Puntos extra al ganarla" numeric placeholder="0" />
      </div>
      <SwitchField
        control={form.control}
        name="is_active"
        label="Se puede ganar"
        hint="Apagada, nadie más la gana; quien ya la tiene la conserva."
      />
    </FormDialog>
  );
}

/* ---------- Premios ---------- */

function Rewards() {
  const query = useAdminRewards();
  const [open, setOpen] = useState<Open<Reward>>(null);
  const create = (
    <Button onClick={() => setOpen({ edit: null })}>
      <Plus />
      Crear premio
    </Button>
  );
  return (
    <>
      <SectionHead text="Se pagan con monedas. La entrega la haces tú y la marcas en Canjes." action={create} />
      <QueryView
        query={query}
        empty={
          <EmptyState
            icon="gift"
            title="Aún no hay premios"
            description="Un almuerzo o una tarde libre funcionan bien para empezar."
            action={create}
          />
        }
      >
        {(items) => (
          <List>
            {items.map((item) => (
              <AdminRow
                key={item.id}
                name={item.name}
                onEdit={() => setOpen({ edit: item })}
                onRemove={() => setOpen({ remove: item })}
              >
                <div className="flex items-center gap-4">
                  <Icon name={item.icon} className="size-6 shrink-0 text-muted-foreground" />
                  <div className="min-w-0 flex-1">
                    <h2 className="font-sans text-base font-semibold">{item.name}</h2>
                    <p className="text-sm text-muted-foreground">
                      {facts(
                        item.stock === null ? "Sin límite de unidades" : plural(item.stock, "unidad", "unidades"),
                        !item.is_active && "Oculto",
                      )}
                    </p>
                  </div>
                  <Points value={item.cost} kind="coins" />
                </div>
              </AdminRow>
            ))}
          </List>
        )}
      </QueryView>
      {open && "edit" in open && <RewardDialog reward={open.edit} onClose={() => setOpen(null)} />}
      {open && "remove" in open && (
        <ConfirmDialog
          title={`¿Eliminar “${open.remove.name}”?`}
          description="Si alguien ya lo canjeó no se puede eliminar: edítalo y apaga “Visible en la tienda”."
          confirmLabel="Eliminar premio"
          destructive
          success="Premio eliminado"
          action={() => api.admin.rewards.remove(open.remove.id)}
          onClose={() => setOpen(null)}
        />
      )}
    </>
  );
}

const rewardSchema = z.object({
  name: requiredText("Ponle un nombre", 120),
  description: optionalText(300),
  icon: z.string(),
  cost: requiredNumber({ min: 1, max: 100_000_000 }),
  stock: optionalNumber({ max: 1_000_000 }),
  is_active: z.boolean(),
});

function RewardDialog({ reward, onClose }: { reward: Reward | null; onClose: () => void }) {
  const form = useForm<z.input<typeof rewardSchema>, unknown, z.output<typeof rewardSchema>>({
    resolver: zodResolver(rewardSchema),
    defaultValues: {
      name: reward?.name ?? "",
      description: reward?.description ?? "",
      icon: reward?.icon ?? "gift",
      cost: numberText(reward?.cost),
      stock: numberText(reward?.stock),
      is_active: reward?.is_active ?? true,
    },
  });
  return (
    <FormDialog
      title={reward ? "Editar premio" : "Crear premio"}
      form={form}
      submitLabel={reward ? "Guardar" : "Crear premio"}
      success={reward ? "Premio guardado" : "Premio creado"}
      onClose={onClose}
      action={(body: RewardInput) => (reward ? api.admin.rewards.update(reward.id, body) : api.admin.rewards.create(body))}
    >
      <TextField control={form.control} name="name" label="Nombre" placeholder="Viernes por la tarde libre" />
      <TextAreaField control={form.control} name="description" label="Descripción" placeholder="Opcional" />
      <IconField control={form.control} name="icon" icons={REWARD_ICONS} />
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField
          control={form.control}
          name="cost"
          label="Costo en monedas"
          numeric
          hint="Cada punto ganado da una moneda."
        />
        <TextField control={form.control} name="stock" label="Unidades disponibles" numeric placeholder="Sin límite" />
      </div>
      <SwitchField control={form.control} name="is_active" label="Visible en la tienda" />
    </FormDialog>
  );
}

/* ---------- Canjes ---------- */

function Redemptions() {
  const format = useFormat();
  const query = useAdminRedemptions();
  const [resolving, setResolving] = useState<{ item: Redemption; deliver: boolean } | null>(null);
  const row = (item: Redemption) => (
    <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
      <div>
        <p className="font-semibold">
          {item.player.name}: {item.reward.name}
        </p>
        <p className="text-sm text-muted-foreground">
          {facts(plural(item.cost, "moneda", "monedas"), `Pedido el ${format.date(item.created_at)}`)}
        </p>
      </div>
      {item.status === "pending" ? (
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setResolving({ item, deliver: false })}>
            Rechazar
          </Button>
          <Button onClick={() => setResolving({ item, deliver: true })}>Marcar entregado</Button>
        </div>
      ) : (
        <RedemptionStatus status={item.status} />
      )}
    </li>
  );
  return (
    <>
      <QueryView
        query={query}
        empty={
          <EmptyState icon="gift" title="Aún no hay canjes" description="Cuando alguien canjee un premio, lo verás aquí para entregarlo." />
        }
      >
        {(items) => {
          const pending = items.filter((item) => item.status === "pending");
          const resolved = items.filter((item) => item.status !== "pending");
          return (
            <div className="space-y-8">
              <section>
                <h2 className="mb-3 font-display text-2xl font-semibold">Por entregar</h2>
                {pending.length ? (
                  <List>{pending.map(row)}</List>
                ) : (
                  <p className="text-muted-foreground">Estás al día: no hay premios por entregar.</p>
                )}
              </section>
              {resolved.length > 0 && (
                <section>
                  <h2 className="mb-3 font-display text-2xl font-semibold">Historial</h2>
                  <List>{resolved.map(row)}</List>
                </section>
              )}
            </div>
          );
        }}
      </QueryView>
      {resolving && (
        <ConfirmDialog
          title={resolving.deliver ? "¿Ya entregaste este premio?" : "¿Rechazar este canje?"}
          description={
            resolving.deliver
              ? `${resolving.item.reward.name}, para ${resolving.item.player.name}.`
              : `${resolving.item.player.name} recupera ${plural(resolving.item.cost, "moneda", "monedas")}.`
          }
          confirmLabel={resolving.deliver ? "Sí, entregado" : "Rechazar y devolver monedas"}
          destructive={!resolving.deliver}
          success={resolving.deliver ? "Premio entregado" : "Canje rechazado"}
          action={() =>
            resolving.deliver
              ? api.admin.deliverRedemption(resolving.item.id)
              : api.admin.rejectRedemption(resolving.item.id)
          }
          onClose={() => setResolving(null)}
        />
      )}
    </>
  );
}
