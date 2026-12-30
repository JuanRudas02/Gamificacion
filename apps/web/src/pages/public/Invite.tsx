import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { AuthLayout, Field, FormError } from "./AuthLayout";

type Invitation = Awaited<ReturnType<typeof api.auth.invite>>;

export default function Invite() {
  const { token = "" } = useParams();
  const { acceptInvite } = useSession();
  const navigate = useNavigate();
  const [invitation, setInvitation] = useState<Invitation | null>(null);
  const [problem, setProblem] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    let current = true;
    api.auth
      .invite(token)
      .then((data) => current && setInvitation(data))
      .catch((cause: Error) => current && setProblem(cause.message));
    return () => {
      current = false;
    };
  }, [token]);

  if (problem) {
    return (
      <AuthLayout title="Este enlace no abre" description={problem}>
        <p className="mb-6 text-muted-foreground">Los enlaces vencen y sólo sirve el más reciente. Pídele a tu líder uno nuevo.</p>
        <Button asChild size="lg" variant="outline"><Link to="/entrar">Ya tengo cuenta</Link></Button>
      </AuthLayout>
    );
  }
  if (!invitation) {
    return (
      <AuthLayout title="Buscando tu camiseta" description="Un momento, estamos leyendo la invitación.">
        <div className="space-y-4" role="status" aria-label="Cargando"><Skeleton className="h-11" /><Skeleton className="h-12" /></div>
      </AuthLayout>
    );
  }

  const isReset = invitation.is_reset;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await acceptInvite(token, password);
      navigate("/app", { replace: true });
    } catch (cause) {
      setError((cause as Error).message);
      setPending(false);
    }
  };

  return (
    <AuthLayout
      title={isReset ? "Pon tu nueva contraseña" : `${invitation.name.split(" ")[0]}, ya tienes camiseta`}
      description={isReset ? <>Es para entrar a <strong className="font-semibold text-foreground">{invitation.org_name}</strong> con {invitation.email}.</> : <>Te unes a <strong className="font-semibold text-foreground">{invitation.org_name}</strong> con {invitation.email}.</>}
    >
      <form onSubmit={submit} className="space-y-5">
        <input type="hidden" name="username" autoComplete="username" value={invitation.email} readOnly />
        <Field label={isReset ? "Contraseña nueva" : "Contraseña"} type="password" name="password" autoComplete="new-password" required minLength={8} hint={isReset ? "Mínimo 8 caracteres. Reemplaza a la anterior." : "Mínimo 8 caracteres. Si este correo ya tiene cuenta, usa la contraseña de siempre."} value={password} onValue={setPassword} />
        <FormError message={error} />
        <Button type="submit" size="lg" className="w-full" disabled={pending}>{pending ? "Entrando…" : isReset ? "Guardar y entrar" : "Entrar al equipo"}</Button>
      </form>
    </AuthLayout>
  );
}
