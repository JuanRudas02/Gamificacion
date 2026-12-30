import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { z } from "zod";

import { Icon, Points } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, type EventResult } from "@/lib/api";
import { useFormat } from "@/lib/format";
import { optionalNumber, optionalText } from "@/lib/forms";
import { useMembers } from "@/lib/queries";
import { SelectField, TextField } from "./fields";
import { FormDialog } from "./FormDialog";
import { ActivityFields, activityDefaults, activityShape, activityType, checkActivity } from "./GoalFields";
import { ListLoading, QueryView } from "./states";
import { eventHasAmount, eventLabel } from "./vocabulary";

const schema = z
  .object({
    ...activityShape,
    member_id: z.string().min(1, "Elige a la persona"),
    title: optionalText(200),
    amount: optionalNumber({ integer: false, max: 9_999_999_999_999 }),
  })
  .superRefine(checkActivity);

interface Outcome {
  result: EventResult;
  type: string;
  name: string;
}

/** Registro manual de una actividad. También sirve para probar las reglas sin tocar el CRM. */
export function ActivityDialog({ title = "Registrar actividad", onClose }: { title?: string; onClose: () => void }) {
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const members = useMembers();

  if (outcome) return <OutcomeDialog {...outcome} onAgain={() => setOutcome(null)} onClose={onClose} />;
  if (!members.data) {
    return (
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>Buscando a tu equipo.</DialogDescription>
          </DialogHeader>
          <QueryView query={members} loading={<ListLoading rows={3} />}>
            {() => null}
          </QueryView>
        </DialogContent>
      </Dialog>
    );
  }
  const people = members.data.filter((member) => member.is_active).sort((a, b) => a.name.localeCompare(b.name, "es"));
  return <ActivityForm title={title} people={people} onOutcome={setOutcome} onClose={onClose} />;
}

interface ActivityFormProps {
  title: string;
  people: { id: string; name: string }[];
  onOutcome: (outcome: Outcome) => void;
  onClose: () => void;
}

function ActivityForm({ title, people, onOutcome, onClose }: ActivityFormProps) {
  const { currency } = useFormat();
  const form = useForm<z.input<typeof schema>, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { ...activityDefaults("deal.won"), member_id: "", title: "", amount: "" },
  });
  const activity = form.watch("activity");
  const withAmount = eventHasAmount(activity);
  // Un monto a medio escribir no debe bloquear el envío desde un campo que ya no se ve.
  useEffect(() => {
    if (!withAmount) form.setValue("amount", "");
  }, [withAmount, form]);
  return (
    <FormDialog
      title={title}
      description="Suma puntos de verdad, con las mismas reglas que lo que llega de tu CRM."
      form={form}
      submitLabel="Registrar"
      action={async (values) => {
        const type = activityType(values);
        const result = await api.admin.createEvent({
          member_id: values.member_id,
          type,
          title: values.title || undefined,
          amount: values.amount ?? undefined,
        });
        return { result, type, name: people.find((person) => person.id === values.member_id)?.name ?? "" };
      }}
      onDone={onOutcome}
      onClose={onClose}
    >
      <SelectField
        control={form.control}
        name="member_id"
        label="¿Quién lo hizo?"
        placeholder="Elige a la persona"
        options={people.map((person) => ({ value: person.id, label: person.name }))}
      />
      <ActivityFields control={form.control} activity={activity} label="¿Qué hizo?" />
      <TextField
        control={form.control}
        name="title"
        label={activity === "deal.won" ? "Nombre del negocio" : "Detalle"}
        placeholder={activity === "deal.won" ? "Contrato anual" : "Opcional"}
        hint={activity === "deal.won" ? "Sale en la Arena junto al nombre y el monto." : undefined}
      />
      {withAmount && (
        <TextField control={form.control} name="amount" label="Monto" numeric suffix={currency} placeholder="25.000.000" />
      )}
    </FormDialog>
  );
}

function OutcomeDialog({ result, type, name, onAgain, onClose }: Outcome & { onAgain: () => void; onClose: () => void }) {
  const scored = result.status === "scored";
  const extras = [
    ...result.badges.map((badge) => ({ icon: "star", text: `Ganó la lámina ${badge}` })),
    ...result.challenges.map((challenge) => ({ icon: "target", text: `Cumplió la misión ${challenge}` })),
  ];
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{scored ? `${name} sumó puntos` : "Quedó registrado, sin puntos"}</DialogTitle>
          <DialogDescription>
            {eventLabel(type)}.{" "}
            {result.duplicate
              ? "Ya estaba registrado, así que no volvió a sumar."
              : scored
                ? "Ya se ve en el ranking."
                : "Ninguna regla activa premia esta actividad, o la persona ya llegó al tope del día."}
          </DialogDescription>
        </DialogHeader>
        {scored && <Points value={result.points} kind="xp" size="lg" />}
        {extras.length > 0 && (
          <ul className="space-y-2 text-sm">
            {extras.map((extra) => (
              <li key={extra.text} className="flex items-center gap-2">
                <Icon name={extra.icon} className="size-5 shrink-0" />
                {extra.text}
              </li>
            ))}
          </ul>
        )}
        <DialogFooter className="gap-2 sm:space-x-0">
          {!scored && !result.duplicate && (
            <Button variant="outline" asChild>
              <Link to="/app/admin/reglas" onClick={onClose}>
                Ver reglas
              </Link>
            </Button>
          )}
          <Button variant="outline" onClick={onAgain}>
            Registrar otra
          </Button>
          <Button onClick={onClose}>Listo</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
