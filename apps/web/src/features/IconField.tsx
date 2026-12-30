import type { Control, FieldPath, FieldValues } from "react-hook-form";

import { Icon } from "@/components/racha";
import { FormField } from "@/components/ui/form";

export const BADGE_ICONS = {
  trophy: "Trofeo", medal: "Medalla", crown: "Corona", star: "Estrella", flame: "Llama", rocket: "Cohete",
  target: "Diana", handshake: "Apretón de manos", phone: "Teléfono", "calendar-check": "Agenda", "file-text": "Propuesta",
  "circle-dollar-sign": "Dinero", gem: "Gema", zap: "Rayo", mountain: "Montaña", shield: "Escudo",
};
export const REWARD_ICONS = {
  gift: "Regalo", coffee: "Café", utensils: "Comida", pizza: "Pizza", "calendar-off": "Día libre", clapperboard: "Cine",
  plane: "Viaje", headphones: "Audífonos", "credit-card": "Bono", "shopping-bag": "Compras", "graduation-cap": "Curso",
  dumbbell: "Gimnasio", ticket: "Entrada", music: "Música", bike: "Bicicleta", heart: "Bienestar",
};

interface IconFieldProps<T extends FieldValues> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  control: Control<T, unknown, any>;
  name: FieldPath<T>;
  icons: Record<string, string>;
}

export function IconField<T extends FieldValues>({ control, name, icons }: IconFieldProps<T>) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => {
        // Conserva un icono puesto por fuera de esta lista en vez de cambiarlo al guardar.
        const options = field.value in icons ? icons : { [field.value]: "Actual", ...icons };
        return (
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Icono</legend>
            <div className="grid grid-cols-6 gap-2 sm:grid-cols-8">
              {Object.entries(options).map(([value, label]) => (
                <label key={value} title={label} className="cursor-pointer">
                  <input
                    type="radio"
                    name={field.name}
                    value={value}
                    checked={field.value === value}
                    onChange={() => field.onChange(value)}
                    className="peer sr-only"
                  />
                  <span className="grid h-11 place-items-center rounded-md border bg-card peer-checked:border-primary peer-checked:bg-primary peer-checked:text-primary-foreground peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2">
                    <Icon name={value} className="size-5" />
                  </span>
                  <span className="sr-only">{label}</span>
                </label>
              ))}
            </div>
          </fieldset>
        );
      }}
    />
  );
}
