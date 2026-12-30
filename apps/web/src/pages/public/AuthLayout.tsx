import { useId, useState, type ComponentProps, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { Logo, Sticker } from "@/components/racha";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { sticker } from "./album";

const FAN = [
  { badge: sticker(8), number: 8, at: "left-[4%] top-[14%] w-[40%] -rotate-[9deg]" },
  { badge: sticker(7), number: 7, at: "right-[4%] top-[4%] w-[36%] rotate-[8deg]" },
  { badge: sticker(9), number: 9, at: "bottom-[2%] left-[31%] w-[45%] rotate-[3deg]" },
];

export function AuthLayout({ title, description, children, footer }: { title: string; description?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="flex flex-col px-5 py-6 sm:px-10 lg:px-16">
        <header><Link to="/" className="block w-fit rounded-sm" aria-label="Racha, ir a la portada"><Logo /></Link></header>
        <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-10">
          <h1 className="text-5xl leading-[0.95] sm:text-6xl">{title}</h1>
          {description && <p className="mt-3 text-lg text-muted-foreground">{description}</p>}
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-8 border-t pt-6 text-muted-foreground">{footer}</div>}
        </main>
      </div>
      <aside className="relative hidden overflow-hidden bg-primary text-white lg:grid lg:place-items-center">
        <div className="w-full max-w-lg px-8">
          <div className="relative aspect-[1/1.02]">
            {FAN.map(({ badge, number, at }) => (
              <div key={badge.name} className={`absolute ${at}`}><Sticker badge={badge} number={number} /></div>
            ))}
          </div>
          <p className="mt-10 text-balance text-center font-display text-4xl font-bold leading-none">Tu próxima lámina ya está en el CRM.</p>
        </div>
      </aside>
    </div>
  );
}

type FieldProps = Omit<ComponentProps<typeof Input>, "id" | "onChange"> & { label: string; hint?: string; onValue?: (value: string) => void };

export function Field({ label, hint, type, onValue, ...props }: FieldProps) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const secret = type === "password";
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="relative">
        <Input
          id={id}
          type={secret && visible ? "text" : type}
          className={secret ? "pr-12" : undefined}
          aria-describedby={hint ? `${id}-hint` : undefined}
          onChange={(event) => onValue?.(event.target.value)}
          {...props}
        />
        {secret && (
          <button
            type="button"
            aria-label={visible ? "Ocultar contraseña" : "Mostrar contraseña"}
            onClick={() => setVisible((v) => !v)}
            className="absolute inset-y-0 right-0 grid w-11 place-items-center rounded-md text-muted-foreground hover:text-foreground"
          >
            {visible ? <EyeOff className="size-5" /> : <Eye className="size-5" />}
          </button>
        )}
      </div>
      {hint && <p id={`${id}-hint`} className="text-sm text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function FormError({ message }: { message: string }) {
  return message ? (
    <p role="alert" className="rounded-md bg-destructive/10 px-3.5 py-3 font-medium text-destructive">{message}</p>
  ) : null;
}
