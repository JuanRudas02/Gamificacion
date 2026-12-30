import { Link, useSearchParams } from "react-router-dom";

import { Logo } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/lib/session";
import { AUDIENCES, PERMISSIONS, type GuideSection } from "./guide-content";

/** Pública a propósito: se comparte por chat, y `?para=vendedor` abre directo en esa parte. */
export default function Guide() {
  const { me } = useSession();
  const [params, setParams] = useSearchParams();
  const asked = params.get("para");
  const mine = me && { owner: "direccion", manager: "lider", player: "vendedor" }[me.member.role];
  const current = AUDIENCES.find(({ id }) => id === asked)?.id ?? mine ?? "direccion";
  return (
    <div className="min-h-dvh bg-background">
      <header className="bg-primary text-white">
        <div className="mx-auto flex h-16 max-w-3xl items-center justify-between px-5">
          <Link to="/" aria-label="Racha, portada" className="rounded-sm">
            <Logo className="text-white [--logo-letter:#0A4D52]" />
          </Link>
          <Button asChild variant="ghost" className="text-white hover:bg-white/10">
            <Link to={me ? "/app" : "/entrar"}>{me ? "Volver a mi equipo" : "Entrar"}</Link>
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-5 pb-20 pt-10">
        <h1 className="text-5xl leading-[0.95] sm:text-6xl">Guía de uso</h1>
        <p className="mt-3 text-lg text-muted-foreground">Elige tu rol y sigue los pasos.</p>
        <Tabs value={current} onValueChange={(para) => setParams({ para }, { replace: true })} className="mt-8">
          <TabsList aria-label="Tu rol">
            {AUDIENCES.map(({ id, label }) => (
              <TabsTrigger key={id} value={id}>
                {label}
              </TabsTrigger>
            ))}
          </TabsList>
          {AUDIENCES.map(({ id, lead, sections }) => (
            <TabsContent key={id} value={id}>
              <p className="max-w-[60ch] text-lg">{lead}</p>
              {sections.map((section) => (
                <Section key={section.title} {...section} />
              ))}
            </TabsContent>
          ))}
        </Tabs>
        <section className="mt-12 border-t pt-8">
          <h2 className="font-display text-3xl font-semibold">Quién puede hacer qué</h2>
          <div className="mt-4 overflow-x-auto rounded-lg border bg-card" role="group" aria-label="Permisos por rol" tabIndex={0}>
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b">
                  <th scope="col" className="px-2 py-3 sm:px-4 font-semibold">Acción</th>
                  {["Vendedor", "Líder", "Dirección"].map((role) => (
                    <th key={role} scope="col" className="px-2 py-3 sm:px-4 text-center font-semibold">{role}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {PERMISSIONS.map(([action, ...allowed]) => (
                  <tr key={action}>
                    <th scope="row" className="px-2 py-3 sm:px-4 font-normal">{action}</th>
                    {allowed.map((yes, index) => (
                      <td key={index} className={`px-2 py-3 sm:px-4 text-center ${yes ? "font-semibold text-success" : "text-muted-foreground"}`}>{yes ? "Sí" : "No"}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-muted-foreground">El líder ve a toda la empresa, no sólo a su equipo.</p>
        </section>
      </main>
    </div>
  );
}

function Section({ title, intro, steps, notes }: GuideSection) {
  return (
    <section className="mt-8">
      <h2 className="font-display text-2xl font-semibold">{title}</h2>
      {intro && <p className="mt-2 max-w-[65ch]">{intro}</p>}
      {steps && (
        <ol className="mt-3 max-w-[65ch] list-decimal space-y-2 pl-6 marker:font-semibold marker:text-primary">
          {steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      )}
      {notes && (
        <ul className={`mt-3 max-w-[65ch] list-disc space-y-2 pl-6 ${steps ? "text-sm text-muted-foreground" : ""}`}>
          {notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
