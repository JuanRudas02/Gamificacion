import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { EmptyState, PageHeader } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { TextField } from "@/features/fields";
import { FormDialog } from "@/features/FormDialog";
import { ActivityFields, activityDefaults, activityShape, activityType, checkActivity } from "@/features/GoalFields";
import { QueryView } from "@/features/states";
import {
  describeRuleLimits,
  describeRulePoints,
  eventHasAmount,
  eventLabel,
  pointsPerUnit,
  rulePointsFor,
  toPointsPer1000,
} from "@/features/vocabulary";
import { api, type Rule, type RuleInput } from "@/lib/api";
import { amountUnit, plural, useFormat } from "@/lib/format";
import { numberText, optionalNumber, parseNumber, requiredNumber, requiredText } from "@/lib/forms";
import { useAction, useRules } from "@/lib/queries";

export default function Rules() {
  const query = useRules();
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const [removing, setRemoving] = useState<Rule | null>(null);
  const create = (
    <Button onClick={() => setEditing("new")}>
      <Plus />
      Crear regla
    </Button>
  );
  return (
    <div className="space-y-6">
      <PageHeader
        title="Reglas"
        description="Deciden cuánto vale cada actividad. Los cambios aplican a lo que pase desde ahora."
        actions={create}
      />
      <QueryView
        query={query}
        empty={
          <EmptyState
            icon="target"
            title="Ninguna actividad da puntos"
            description="Crea la primera regla, por ejemplo 100 puntos por negocio ganado."
            action={create}
          />
        }
      >
        {(rules) => (
          <ul className="divide-y rounded-lg border bg-card">
            {rules.map((rule) => (
              <RuleRow key={rule.id} rule={rule} onEdit={() => setEditing(rule)} onRemove={() => setRemoving(rule)} />
            ))}
          </ul>
        )}
      </QueryView>
      {editing && <RuleDialog rule={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {removing && (
        <ConfirmDialog
          title={`¿Eliminar “${removing.name}”?`}
          description="Los puntos que ya dio se conservan. Si sólo quieres pausarla, apágala con el interruptor."
          confirmLabel="Eliminar regla"
          destructive
          success="Regla eliminada"
          action={() => api.admin.rules.remove(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  );
}

function RuleRow({ rule, onEdit, onRemove }: { rule: Rule; onEdit: () => void; onRemove: () => void }) {
  const { currency } = useFormat();
  const toggle = useAction((is_active: boolean) => api.admin.rules.update(rule.id, { is_active }));
  const limits = describeRuleLimits(rule, currency);
  const activity = eventLabel(rule.event_type);
  return (
    <li className="flex items-center gap-3 px-4 py-4 sm:gap-6 sm:px-5">
      <div className={`min-w-0 flex-1 ${rule.is_active ? "" : "text-muted-foreground"}`}>
        <h2 className="font-sans text-base font-semibold">
          {activity}: {describeRulePoints(rule, currency)}
        </h2>
        <p className="text-sm text-muted-foreground">
          {[rule.name !== activity && rule.name, ...limits, !rule.is_active && "En pausa"].filter(Boolean).join(" · ") ||
            "Sin topes"}
        </p>
      </div>
      <div className="flex shrink-0 items-center sm:gap-1">
        <Switch
          checked={toggle.isPending ? toggle.variables : rule.is_active}
          disabled={toggle.isPending}
          onCheckedChange={(checked) => toggle.mutate(checked)}
          aria-label={`Regla ${rule.name} activa`}
          className="mr-2"
        />
        <Button variant="ghost" size="icon" onClick={onEdit} aria-label={`Editar ${rule.name}`}>
          <Pencil />
        </Button>
        <Button variant="ghost" size="icon" onClick={onRemove} aria-label={`Eliminar ${rule.name}`}>
          <Trash2 />
        </Button>
      </div>
    </li>
  );
}

const schema = z
  .object({
    ...activityShape,
    name: requiredText("Ponle un nombre", 120),
    points: requiredNumber({ max: 1_000_000 }),
    per_unit: optionalNumber({ min: 0.1, integer: false, max: 1_000_000 }),
    max_points: optionalNumber({ min: 1, max: 1_000_000 }),
    daily_cap: optionalNumber({ min: 1, max: 10_000 }),
    min_amount: optionalNumber({ integer: false, max: 9_999_999_999_999 }),
  })
  .superRefine(checkActivity)
  .refine((values) => values.points > 0 || !!values.per_unit, {
    path: ["points"],
    message: "La regla debe dar puntos: fijos, por monto o ambos",
  });

const orZero = (text: string) => {
  const value = parseNumber(text);
  return value && value > 0 ? value : 0;
};

function RuleDialog({ rule, onClose }: { rule: Rule | null; onClose: () => void }) {
  const format = useFormat();
  const { currency } = format;
  const unit = amountUnit(currency);
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      ...activityDefaults(rule?.event_type ?? "deal.won"),
      name: rule?.name ?? "",
      points: numberText(rule?.points),
      per_unit: rule?.points_per_1000 ? numberText(pointsPerUnit(rule.points_per_1000, currency)) : "",
      max_points: numberText(rule?.max_points),
      daily_cap: numberText(rule?.daily_cap),
      min_amount: numberText(rule?.min_amount),
    },
  });
  const values = form.watch();
  const withAmount = eventHasAmount(activityType(values));
  const draft = {
    points: orZero(values.points),
    points_per_1000: withAmount ? toPointsPer1000(orZero(values.per_unit), currency) : 0,
    max_points: orZero(values.max_points) || null,
    daily_cap: orZero(values.daily_cap) || null,
    min_amount: withAmount ? orZero(values.min_amount) || null : null,
  };
  const sample = Math.max(unit.size * 20, draft.min_amount ?? 0);

  return (
    <FormDialog
      title={rule ? "Editar regla" : "Crear regla"}
      form={form}
      success={rule ? "Regla guardada" : "Regla creada"}
      submitLabel={rule ? "Guardar" : "Crear regla"}
      onClose={onClose}
      action={(output) => {
        const body: RuleInput = {
          name: output.name,
          event_type: activityType(output),
          points: output.points,
          points_per_1000: withAmount ? toPointsPer1000(output.per_unit ?? 0, currency) : 0,
          max_points: output.max_points,
          daily_cap: output.daily_cap,
          min_amount: withAmount ? output.min_amount || null : null,
          is_active: rule?.is_active ?? true,
        };
        return rule ? api.admin.rules.update(rule.id, body) : api.admin.rules.create(body);
      }}
    >
      <ActivityFields control={form.control} activity={values.activity} label="Cuando pase esto" />
      <TextField control={form.control} name="name" label="Nombre de la regla" placeholder="Cierre de negocio" />
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField control={form.control} name="points" label="Puntos fijos" numeric placeholder="100" />
        {withAmount && (
          <TextField
            control={form.control}
            name="per_unit"
            label={`Puntos por cada ${unit.label}`}
            numeric
            placeholder="0"
            hint={`Por cada ${format.money(unit.size)} del monto.`}
          />
        )}
        <TextField
          control={form.control}
          name="daily_cap"
          label="Veces al día que suma"
          numeric
          placeholder="Sin tope"
          hint="Por persona. Evita que se infle el conteo."
        />
        <TextField control={form.control} name="max_points" label="Máximo de puntos cada vez" numeric placeholder="Sin tope" />
        {withAmount && (
          <TextField
            control={form.control}
            name="min_amount"
            label="Monto mínimo"
            numeric
            suffix={currency}
            placeholder="Sin mínimo"
          />
        )}
      </div>
      {(draft.points > 0 || draft.points_per_1000 > 0) && (
        <div className="rounded-md bg-muted px-4 py-3 text-sm" aria-live="polite">
          <p className="font-semibold">
            {eventLabel(activityType(values)) || "Actividad"}: {describeRulePoints(draft, currency)}
          </p>
          {draft.points_per_1000 > 0 && (
            <p className="text-muted-foreground">
              Ejemplo: uno de {format.money(sample)} da {plural(rulePointsFor(draft, sample), "punto", "puntos")}.
            </p>
          )}
        </div>
      )}
    </FormDialog>
  );
}
