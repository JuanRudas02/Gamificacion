/** Campos de formulario sobre react-hook-form: etiqueta, ayuda y error siempre conectados. */
import type { ReactNode } from "react";
import type { Control, FieldPath, FieldValues } from "react-hook-form";

import { FormControl, FormDescription, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

interface BaseProps<T extends FieldValues> {
  // `any` en la salida: el control sirve igual si el esquema transforma los valores.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  control: Control<T, unknown, any>;
  name: FieldPath<T>;
  label: string;
  hint?: ReactNode;
}

interface TextFieldProps<T extends FieldValues> extends BaseProps<T> {
  type?: "text" | "email" | "date" | "url" | "password";
  placeholder?: string;
  /** Teclado numérico en el celular. */
  numeric?: boolean;
  suffix?: string;
  autoComplete?: string;
}

export function TextField<T extends FieldValues>(props: TextFieldProps<T>) {
  const { control, name, label, hint, type = "text", placeholder, numeric, suffix, autoComplete = "off" } = props;
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => (
        <FormItem>
          <FormLabel>{label}</FormLabel>
          <div className="flex items-center gap-2">
            <FormControl>
              <Input
                {...field}
                type={type}
                placeholder={placeholder}
                inputMode={numeric ? "decimal" : undefined}
                autoComplete={autoComplete}
              />
            </FormControl>
            {suffix && <span className="shrink-0 text-sm text-muted-foreground">{suffix}</span>}
          </div>
          {hint && <FormDescription>{hint}</FormDescription>}
          <FormMessage />
        </FormItem>
      )}
    />
  );
}

export function TextAreaField<T extends FieldValues>({
  control,
  name,
  label,
  hint,
  placeholder,
}: BaseProps<T> & { placeholder?: string }) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => (
        <FormItem>
          <FormLabel>{label}</FormLabel>
          <FormControl>
            <Textarea {...field} rows={2} placeholder={placeholder} />
          </FormControl>
          {hint && <FormDescription>{hint}</FormDescription>}
          <FormMessage />
        </FormItem>
      )}
    />
  );
}

export interface Option {
  value: string;
  label: ReactNode;
}

export function SelectField<T extends FieldValues>({
  control,
  name,
  label,
  hint,
  options,
  placeholder = "Elige una opción",
}: BaseProps<T> & { options: Option[]; placeholder?: string }) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => (
        <FormItem>
          <FormLabel>{label}</FormLabel>
          <Select value={field.value} onValueChange={field.onChange}>
            <FormControl>
              <SelectTrigger ref={field.ref} onBlur={field.onBlur}>
                <SelectValue placeholder={placeholder} />
              </SelectTrigger>
            </FormControl>
            <SelectContent>
              {options.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {hint && <FormDescription>{hint}</FormDescription>}
          <FormMessage />
        </FormItem>
      )}
    />
  );
}

export function SwitchField<T extends FieldValues>({ control, name, label, hint }: BaseProps<T>) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => (
        <FormItem className="flex items-center justify-between gap-4 space-y-0">
          <div className="space-y-1">
            <FormLabel>{label}</FormLabel>
            {hint && <FormDescription>{hint}</FormDescription>}
          </div>
          <FormControl>
            <Switch checked={field.value} onCheckedChange={field.onChange} />
          </FormControl>
        </FormItem>
      )}
    />
  );
}

/** Botones de color con nombre accesible; la selección no depende sólo del color. */
export const TEAM_COLORS = [
  { value: "#0A4D52", label: "Petróleo" },
  { value: "#F4502A", label: "Coral" },
  { value: "#FFC21A", label: "Mango" },
  { value: "#12875A", label: "Verde" },
  { value: "#2B5FC2", label: "Azul" },
  { value: "#8A3B6B", label: "Vino" },
  { value: "#7A5230", label: "Café" },
  { value: "#4F6B6C", label: "Gris" },
];

export function ColorField<T extends FieldValues>({ control, name, label }: BaseProps<T>) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => {
        const custom = TEAM_COLORS.some((color) => color.value.toLowerCase() === String(field.value).toLowerCase());
        const colors = custom ? TEAM_COLORS : [...TEAM_COLORS, { value: field.value as string, label: "Actual" }];
        return (
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">{label}</legend>
            <div className="flex flex-wrap gap-2">
              {colors.map((color) => (
                <label key={color.value} className="cursor-pointer" title={color.label}>
                  <input
                    type="radio"
                    name={field.name}
                    value={color.value}
                    checked={String(field.value).toLowerCase() === color.value.toLowerCase()}
                    onChange={() => field.onChange(color.value)}
                    className="peer sr-only"
                  />
                  <span
                    className="block size-10 rounded-md border-2 border-card outline outline-2 outline-transparent peer-checked:outline-foreground peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-4"
                    style={{ backgroundColor: color.value }}
                  />
                  <span className="sr-only">{color.label}</span>
                </label>
              ))}
            </div>
            <FormMessage />
          </fieldset>
        );
      }}
    />
  );
}
