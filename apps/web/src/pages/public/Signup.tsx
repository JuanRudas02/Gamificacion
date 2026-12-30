import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useSession } from "@/lib/session";
import { AuthLayout, Field, FormError } from "./AuthLayout";

export default function Signup() {
  const { signup } = useSession();
  const [form, setForm] = useState({ company: "", name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const bind = (key: keyof typeof form) => ({ name: key, value: form[key], onValue: (value: string) => setForm((f) => ({ ...f, [key]: value })) });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await signup({ company: form.company.trim(), name: form.name.trim(), email: form.email.trim(), password: form.password });
    } catch (cause) {
      setError((cause as Error).message);
      setPending(false);
    }
  };

  return (
    <AuthLayout
      title="Arma tu equipo"
      description="Empiezas con reglas, 12 láminas, 3 misiones y 5 premios listos. Luego los cambias a tu gusto."
      footer={
        <p>
          ¿Ya tienes cuenta? <Link to="/entrar" className="font-semibold text-primary underline underline-offset-4">Entra aquí</Link>
        </p>
      }
    >
      <form onSubmit={submit} className="space-y-5">
        <Field label="Empresa" autoComplete="organization" required maxLength={120} {...bind("company")} />
        <Field label="Tu nombre" autoComplete="name" required maxLength={120} {...bind("name")} />
        <Field label="Correo de trabajo" type="email" autoComplete="email" inputMode="email" required hint="El mismo que usas en el CRM: así sabemos qué actividad es tuya." {...bind("email")} />
        <Field label="Contraseña" type="password" autoComplete="new-password" required minLength={8} hint="Mínimo 8 caracteres." {...bind("password")} />
        <FormError message={error} />
        <Button type="submit" size="lg" className="w-full" disabled={pending}>{pending ? "Creando la cuenta…" : "Crear cuenta"}</Button>
      </form>
    </AuthLayout>
  );
}
