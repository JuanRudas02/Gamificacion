/** Actividad y meta: los mismos campos sirven para misiones, láminas y reglas. */
import type { Control, FieldPath, FieldValues } from "react-hook-form";
import { z } from "zod";

import type { Metric } from "@/lib/api";
import { SelectField, TextField } from "./fields";
import { EVENT_TYPE_PATTERN, EVENT_TYPES, METRIC_LABEL } from "./vocabulary";

const CUSTOM = "custom";
export const activityShape = { activity: z.string(), custom_type: z.string().trim().toLowerCase() };

export const activityDefaults = (type: string) => {
  const known = !type || EVENT_TYPES.some((item) => item.type === type);
  return { activity: known ? type || EVENT_TYPES[0].type : CUSTOM, custom_type: known ? "" : type };
};
export const activityType = (values: { activity: string; custom_type: string }) =>
  values.activity === CUSTOM ? values.custom_type : values.activity;
export const checkActivity = (values: { activity: string; custom_type: string }, ctx: z.RefinementCtx) => {
  if (values.activity === CUSTOM && !EVENT_TYPE_PATTERN.test(values.custom_type)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["custom_type"],
      message: "Usa minúsculas y un punto, por ejemplo: demo.realizada",
    });
  }
};

const ACTIVITY_OPTIONS = [
  ...EVENT_TYPES.map(({ type, label }) => ({ value: type, label })),
  { value: CUSTOM, label: "Otra, enviada por tu integración" },
];

interface ActivityFieldsProps<T extends FieldValues> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  control: Control<T, unknown, any>;
  activity: string;
  label?: string;
}

export function ActivityFields<T extends FieldValues>({ control, activity, label = "Actividad" }: ActivityFieldsProps<T>) {
  return (
    <>
      <SelectField control={control} name={"activity" as FieldPath<T>} label={label} options={ACTIVITY_OPTIONS} />
      {activity === CUSTOM && (
        <TextField
          control={control}
          name={"custom_type" as FieldPath<T>}
          label="Nombre técnico de la actividad"
          placeholder="demo.realizada"
          hint="Pídeselo a quien conecta tu sistema por la API."
        />
      )}
    </>
  );
}

export const needsActivity = (metric: Metric) => metric === "event_count" || metric === "event_amount";
export const metricOptions = (metrics: Metric[]) => metrics.map((value) => ({ value, label: METRIC_LABEL[value] }));
export const TARGET_LABEL: Record<Metric, string> = {
  xp: "Puntos por alcanzar",
  event_count: "Cuántas veces",
  event_amount: "Monto por alcanzar",
  streak: "Días seguidos",
};
