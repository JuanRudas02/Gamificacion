import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useSession } from "@/lib/session";
import { AuthLayout, Field, FormError } from "./AuthLayout";
import { useDemo } from "./useDemo";

export default function Login() {
  const { login } = useSession();
  const demo = useDemo();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  // Al iniciar sesión, la ruta para invitados lleva sola a donde la persona quería ir.
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await login(email.trim(), password);
    } catch (cause) {
      setError((cause as Error).message);
      setPending(false);
    }
  };

  return (
    <AuthLayout
      title="Entra a la cancha"
      description="Tus puntos, tu racha y tu álbum te están esperando."
      footer={
        <>
          <p>
            ¿Tu empresa aún no usa Racha? <Link to="/crear" className="font-semibold text-primary underline underline-offset-4">Crea la cuenta</Link>
          </p>
          <p className="mt-2">
            ¿Sólo quieres mirar?{" "}
            <button type="button" disabled={demo.pending} onClick={() => void demo.start()} className="font-semibold text-primary underline underline-offset-4 disabled:opacity-60">
              {demo.pending ? "Preparando la demo…" : "Prueba la demo"}
            </button>
          </p>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-5">
        <Field label="Correo" type="email" name="email" autoComplete="email" inputMode="email" required value={email} onValue={setEmail} />
        <Field label="Contraseña" type="password" name="password" autoComplete="current-password" required value={password} onValue={setPassword} />
        <FormError message={error || demo.error} />
        <Button type="submit" size="lg" className="w-full" disabled={pending}>{pending ? "Entrando…" : "Entrar"}</Button>
      </form>
    </AuthLayout>
  );
}
