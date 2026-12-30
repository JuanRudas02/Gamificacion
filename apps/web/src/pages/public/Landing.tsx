import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check } from "lucide-react";
import { CoinIcon, Icon, Jersey, LevelBar, Logo, Points, ProgressTrack, Sticker, StreakFlame } from "@/components/racha";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/lib/session";
import { cn } from "@/lib/utils";
import { SAMPLE_ALBUM } from "./album";
import { LiveStage } from "./LiveStage";
import { PLAN_FAQ } from "./plan-data";
import { Plans } from "./Plans";
import { useDemo } from "./useDemo";

const wrap = "mx-auto w-full max-w-[82rem] px-5 sm:px-8";

const SECTIONS = [
  ["#como-funciona", "Cómo funciona"],
  ["#album", "El álbum"],
  ["#integraciones", "Integraciones"],
  ["#planes", "Planes"],
  ["#preguntas", "Preguntas"],
] as const;

type Demo = ReturnType<typeof useDemo>;

function Actions({ demo, dark = false, className }: { demo: Demo; dark?: boolean; className?: string }) {
  const { me } = useSession();
  return (
    <div className={className}>
      <div className="flex flex-wrap gap-3">
        {me ? (
          <Button asChild size="lg" variant={dark ? "mango" : "default"}><Link to="/app">Ir a mi equipo <ArrowRight /></Link></Button>
        ) : (
          <>
            <Button size="lg" variant={dark ? "mango" : "default"} disabled={demo.pending} onClick={() => void demo.start()}>
              {demo.pending ? "Preparando la demo…" : "Probar la demo"}
            </Button>
            <Button asChild size="lg" variant="outline" className={dark ? "border-white/45 bg-transparent text-white hover:border-white hover:bg-white/10" : "bg-transparent"}>
              <Link to="/crear">Crear cuenta</Link>
            </Button>
          </>
        )}
      </div>
      {demo.error && <p role="alert" className={cn("mt-3 font-medium", dark ? "text-mango" : "text-destructive")}>{demo.error}</p>}
    </div>
  );
}

/* ---------- Cómo funciona ---------- */

const STEPS: { title: string; text: string; proof: ReactNode }[] = [
  {
    title: "Alguien cierra un negocio",
    text: "Lo marca como ganado en su CRM, igual que siempre. Ese es todo el trabajo del vendedor.",
    proof: (
      <div className="w-full rounded-lg border bg-card p-4">
        <p className="text-sm font-semibold text-success">Negocio ganado</p>
        <p className="mt-1 font-semibold leading-tight">Grupo Nogal, renovación anual</p>
        <p className="mt-3 font-display text-3xl font-bold leading-none">$ 18.400.000</p>
      </div>
    ),
  },
  {
    title: "Racha reparte los puntos",
    text: "Aplica las reglas que tú definiste, con topes para que nadie gane inflando actividad.",
    proof: (
      <dl className="w-full text-[0.9375rem]">
        {[["Negocio ganado", "+300"], ["5 por cada millón", "+92"]].map(([rule, pts]) => (
          <div key={rule} className="flex items-baseline justify-between border-b py-2"><dt>{rule}</dt><dd className="font-display text-xl font-bold">{pts}</dd></div>
        ))}
        <div className="flex items-end justify-between pt-3"><dt className="font-semibold">Total</dt><dd><Points value={392} size="lg" /></dd></div>
      </dl>
    ),
  },
  {
    title: "La sala lo celebra",
    text: "La Arena, en la TV de la oficina, muestra quién cerró y cuánto. En el celular se pega una lámina.",
    proof: (
      <div className="grid w-full place-items-center gap-2 rounded-lg bg-arena px-4 py-5 text-center text-white">
        <Jersey name="Valentina Ríos" color="#9ADBCB" size={52} />
        <p className="font-display text-3xl font-bold leading-[0.95] text-mango">Valentina cerró<br />$ 18.400.000</p>
      </div>
    ),
  },
  {
    title: "Los puntos se vuelven premios",
    text: "Cada punto da una moneda. El equipo canjea y el líder entrega, con todo registrado.",
    proof: (
      <div className="flex w-full items-center gap-4 rounded-lg border bg-card p-4">
        <span className="grid size-14 shrink-0 place-items-center rounded-lg bg-mango"><Icon name="utensils" className="size-7" /></span>
        <div>
          <p className="font-semibold leading-tight">Almuerzo pago</p>
          <p className="mt-1 flex items-center gap-1.5 font-display text-2xl font-bold leading-none"><CoinIcon /> 1.500</p>
        </div>
      </div>
    ),
  },
];

/* ---------- Vendedor y líder ---------- */

const MISSIONS = [
  { title: "Cinco en la agenda", current: "4 de 5 reuniones", value: 0.8 },
  { title: "Teléfonos calientes, en equipo", current: "98 de 150 llamadas", value: 0.65 },
];
const AT_RISK = [
  { name: "Lucía Herrera", color: "#F4502A", days: "3 días sin actividad" },
  { name: "Tomás Vega", color: "#12875A", days: "5 días sin actividad" },
];
const WEEK = [["Lun", 62], ["Mar", 81], ["Mié", 47], ["Jue", 90], ["Vie", 74]] as const;

function CheckList({ items, dark }: { items: string[]; dark?: boolean }) {
  return (
    <ul className="mt-6 space-y-2.5 text-lg">
      {items.map((item) => (
        <li key={item} className="flex gap-3"><Check aria-hidden="true" className={cn("mt-1 size-5 shrink-0", dark ? "text-mango" : "text-success")} />{item}</li>
      ))}
    </ul>
  );
}

/* ---------- API ---------- */

const CODE = {
  enviar: `curl -X POST https://tu-racha.com/api/v1/events \\
  -H "X-API-Key: rk_live_..." \\
  -H "Content-Type: application/json" \\
  -d '{
    "external_id": "negocio-8841",
    "type": "deal.won",
    "player_email": "valentina@tuempresa.com",
    "title": "Grupo Nogal, renovación anual",
    "amount": 18400000
  }'`,
  recibir: `{
  "id": "0b9e6c1e-5a0f-4f0e-9d55-1f6f0f1c2a77",
  "status": "scored",
  "duplicate": false,
  "points": 392,
  "badges": ["Goleador"],
  "challenges": []
}`,
  avisar: `POST https://tuempresa.com/racha
X-Racha-Signature: t=1767024000,v1=5f2b...

points.awarded        alguien sumó puntos
badge.earned          alguien ganó una lámina
level.up              alguien subió de nivel
challenge.completed   se cumplió una misión
reward.redeemed       alguien canjeó un premio`,
};

const CONNECTIONS = [
  ["GoHighLevel", "Pegas un enlace en tu flujo de trabajo. Cada oportunidad ganada suma en el acto."],
  ["n8n, Zapier y Make", "El mismo enlace recibe datos de casi cualquier programa: tu CRM, una hoja de cálculo o un formulario."],
  ["HubSpot", "Pegas un token de app privada. Trae negocios ganados, llamadas y reuniones."],
  ["Pipedrive", "Pegas tu token de API. Mismo resultado, sin instalar nada."],
  ["Cualquier otro CRM", "Una llamada a la API por evento. Con documentación OpenAPI para tu equipo técnico."],
];

/* ---------- Preguntas ---------- */

const FAQ = [
  ["¿Mi equipo tiene que llenar algo nuevo?", "No. Racha lee lo que ya se registra en el CRM. Lo único que hace cada persona es entrar con el mismo correo que usa allí, porque así sabemos qué actividad es suya."],
  ["¿Cuánto tarda en verse un cierre?", "Si llega por la API o por un enlace de GoHighLevel, n8n, Zapier o Make, puntúa apenas lo recibimos. Desde HubSpot y Pipedrive llega en torno a un minuto mientras la Arena esté abierta; si no lo está, en la siguiente sincronización."],
  ["¿Se puede hacer trampa?", "Se puede dificultar mucho: cada evento cuenta una sola vez y puedes poner topes diarios, topes por evento y montos mínimos. Lo que Racha no juzga es la calidad de una llamada, y si un negocio ganado se reabre, el líder debe ajustar los puntos a mano."],
  ["¿No desanima a quienes van de últimos?", "Es un riesgo real de cualquier ranking. Por eso también hay misiones contra una meta propia, misiones de equipo, rachas y láminas que no exigen ser el primero, y el ranking vuelve a empezar cada semana."],
  ["¿Me garantizan más ventas?", "No. Racha hace visible la actividad y le da valor a registrarla. Si eso mueve tus ventas, lo vas a ver en tus propios datos."],
  ["¿Qué no hace todavía?", "No liquida comisiones, no envía correos, no tiene app en las tiendas (funciona en el navegador del celular y avisa por Telegram) y no ofrece inicio de sesión único."],
  ["¿Qué pasa con los datos de la demo?", "La demo crea un equipo ficticio sólo para ti y se borra a las 24 horas. No pide correo."],
];

/* ---------- Página ---------- */

export default function Landing() {
  const demo = useDemo();
  const { me } = useSession();

  return (
    <div className="overflow-x-clip bg-background">
      <div className="bg-primary text-white">
        <header className={cn(wrap, "flex h-[4.5rem] items-center gap-8")}>
          <Link to="/" aria-label="Racha, portada" className="rounded-sm focus-visible:ring-mango focus-visible:ring-offset-0">
            <Logo className="text-white [--logo-letter:#0A4D52]" />
          </Link>
          <nav aria-label="Secciones" className="ml-4 hidden gap-7 font-medium text-white/85 lg:flex">
            {SECTIONS.map(([href, label]) => <a key={href} href={href} className="hover:text-white hover:underline hover:underline-offset-8">{label}</a>)}
          </nav>
          <Button asChild variant="ghost" className="ml-auto text-white hover:bg-white/10">
            <Link to={me ? "/app" : "/entrar"}>{me ? "Ir a mi equipo" : "Entrar"}</Link>
          </Button>
        </header>

        <section className={cn(wrap, "grid grid-cols-[minmax(0,1fr)] items-center gap-10 pb-16 pt-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.12fr)] lg:gap-14 lg:pb-20 lg:pt-8")}>
          <div>
            <h1 className="text-[clamp(3.75rem,7.4vw,7.25rem)] leading-[0.86]">Cada cierre mueve el marcador</h1>
            <p className="mt-6 max-w-[34ch] text-xl leading-snug text-white/90 sm:text-[1.375rem]">
              Racha escucha tu CRM y convierte el trabajo del equipo comercial en puntos, misiones, láminas y premios.
            </p>
            <Actions demo={demo} dark className="mt-8" />
            <p className="mt-4 text-white/75">La demo abre sin registro, con un equipo ficticio.</p>
          </div>
          <LiveStage />
        </section>
      </div>

      <main>
        <section id="como-funciona" className={cn(wrap, "scroll-mt-6 py-20 lg:py-28")}>
          <h2 className="max-w-[16ch] text-5xl leading-[0.92] sm:text-7xl">Una venta, de principio a premio</h2>
          <ol className="mt-12 grid gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(({ title, text, proof }, index) => (
              <li key={title} className="flex flex-col">
                <div className="flex items-end sm:min-h-[11rem]">{proof}</div>
                <div className="mt-6 flex items-center gap-3" aria-hidden="true">
                  <span className="font-display text-4xl font-bold leading-none text-primary">{index + 1}</span>
                  <span className="h-[3px] flex-1 bg-primary" />
                </div>
                <h3 className="mt-4 text-3xl leading-none">{title}</h3>
                <p className="mt-2 text-muted-foreground">{text}</p>
              </li>
            ))}
          </ol>
          <p className="mt-10 text-sm text-muted-foreground">Nombres, montos y premios de ejemplo.</p>
        </section>

        <section id="album" className="scroll-mt-0 border-y bg-card py-20 lg:py-28">
          <div className={wrap}>
            <div className="grid items-end gap-6 lg:grid-cols-2">
              <h2 className="text-5xl leading-[0.92] sm:text-7xl">El álbum que nadie quiere dejar a medias</h2>
              <p className="max-w-[52ch] text-lg text-muted-foreground lg:justify-self-end">
                Tu cuenta trae 12 láminas y puedes crear las tuyas. Las comunes premian el hábito, las raras el esfuerzo y las legendarias se cuentan con los dedos. Pasa el cursor o el dedo sobre una holográfica.
              </p>
            </div>
            <ul className="mt-12 grid grid-cols-3 gap-3 sm:grid-cols-4 sm:gap-5 lg:grid-cols-6 lg:gap-6">
              {SAMPLE_ALBUM.map((badge, index) => <li key={badge.name}><Sticker badge={badge} number={index + 1} /></li>)}
            </ul>
          </div>
        </section>

        <section aria-label="Para quién es" className="grid lg:grid-cols-2">
          <div className="px-5 py-20 sm:px-8 lg:py-28 lg:pl-[max(2rem,calc((100vw-82rem)/2+2rem))] lg:pr-14">
            <div className="mx-auto w-full max-w-[36rem] lg:mx-0 lg:max-w-none">
              <p className="font-semibold text-primary">Para el vendedor</p>
              <h2 className="mt-2 text-5xl leading-[0.92] sm:text-6xl">Sabes qué te falta, hoy</h2>
              <CheckList items={["Puntos y racha en el celular, sin abrir el CRM", "Una misión propia y otra con tu equipo", "Monedas que se canjean por premios reales"]} />
              <div className="mt-10 rounded-xl border bg-card p-5 sm:p-6">
                <div className="flex items-center gap-5">
                  <StreakFlame days={9} active size="lg" />
                  <div className="min-w-0 flex-1">
                    <p className="font-display text-3xl font-bold leading-none">9 días de racha</p>
                    <p className="mt-1 text-muted-foreground">Ya sumaste hoy. Los fines de semana no cuentan.</p>
                  </div>
                </div>
                <LevelBar className="mt-5 border-t pt-5" xp={2860} level={{ number: 3, name: "Cazador", min_xp: 1500, next_xp: 3500, progress: 0.68 }} />
                <ul className="mt-5 space-y-4 border-t pt-5">
                  {MISSIONS.map((m) => (
                    <li key={m.title}>
                      <div className="mb-2 flex items-baseline justify-between gap-3"><span className="font-semibold">{m.title}</span><span className="shrink-0 text-sm text-muted-foreground">{m.current}</span></div>
                      <ProgressTrack value={m.value} label={m.title} />
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className="bg-arena px-5 py-20 text-arena-foreground sm:px-8 lg:py-28 lg:pl-14 lg:pr-[max(2rem,calc((100vw-82rem)/2+2rem))]">
            <div className="mx-auto w-full max-w-[36rem] lg:mx-0 lg:max-w-none">
              <p className="font-semibold text-mango">Para el líder</p>
              <h2 className="mt-2 text-5xl leading-[0.92] sm:text-6xl">Ves la semana mientras pasa</h2>
              <CheckList dark items={["Quién necesita ayuda antes de que cierre el mes", "Reglas y misiones que cambias sin pedir soporte", "La Arena en la TV, sin armar presentaciones"]} />
              <div className="mt-10 rounded-xl bg-arena-raised p-5 sm:p-6">
                <div className="flex items-baseline justify-between"><p className="font-display text-2xl font-bold leading-none">Actividad de la semana</p><p className="text-sm text-arena-muted">354 eventos</p></div>
                <div className="mt-5 grid h-40 grid-cols-5 items-end gap-3" role="img" aria-label="Eventos por día: lunes 62, martes 81, miércoles 47, jueves 90, viernes 74">
                  {WEEK.map(([day, value]) => (
                    <div key={day} className="flex h-full flex-col justify-end gap-1.5 text-center text-sm">
                      <span className="font-display text-lg font-bold leading-none">{value}</span>
                      <span className={cn("rounded-t-[4px]", value === 90 ? "bg-mango" : "bg-[#9ADBCB]")} style={{ height: value * 1.1 }} />
                      <span className="text-arena-muted">{day}</span>
                    </div>
                  ))}
                </div>
                <p className="mt-6 border-t border-arena-border pt-5 font-display text-2xl font-bold leading-none">Conviene hablar con</p>
                <ul className="mt-3 space-y-3">
                  {AT_RISK.map((p) => (
                    <li key={p.name} className="flex items-center gap-3"><Jersey name={p.name} color={p.color} size={40} /><span className="flex-1 font-semibold">{p.name}</span><span className="text-sm text-arena-muted">{p.days}</span></li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section id="integraciones" className={cn(wrap, "scroll-mt-6 py-20 lg:py-28")}>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-12 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1fr)] lg:gap-16">
            <div>
              <h2 className="text-5xl leading-[0.92] sm:text-7xl">Se conecta al CRM que ya usas</h2>
              <dl className="mt-8">
                {CONNECTIONS.map(([name, text]) => (
                  <div key={name} className="border-t py-5"><dt className="font-display text-2xl font-bold leading-none">{name}</dt><dd className="mt-1.5 text-muted-foreground">{text}</dd></div>
                ))}
              </dl>
              <Button asChild variant="link" className="h-auto p-0 text-base"><a href="/api/v1/docs">Ver la documentación de la API</a></Button>
            </div>
            <Tabs defaultValue="enviar" className="min-w-0 self-start overflow-hidden rounded-xl bg-arena text-arena-foreground">
              <TabsList className="border-arena-border px-5 pt-2 text-arena-muted">
                {([["enviar", "Envías un evento"], ["recibir", "Recibes los puntos"], ["avisar", "Racha te avisa"]] as const).map(([value, label]) => (
                  <TabsTrigger key={value} value={value} className="hover:text-white focus-visible:ring-mango data-[state=active]:border-mango data-[state=active]:text-white">{label}</TabsTrigger>
                ))}
              </TabsList>
              {Object.entries(CODE).map(([value, code]) => (
                <TabsContent key={value} value={value} className="mt-0">
                  <pre tabIndex={0} className="min-h-[20rem] overflow-x-auto p-5 font-mono text-[0.8125rem] leading-relaxed sm:p-7 sm:text-sm"><code>{code}</code></pre>
                </TabsContent>
              ))}
            </Tabs>
          </div>
        </section>

        <section id="planes" className="scroll-mt-0 border-t py-20 lg:py-28">
          <div className={wrap}><Plans /></div>
        </section>

        <section id="preguntas" className="scroll-mt-0 border-t bg-card py-20 lg:py-28">
          <div className={cn(wrap, "grid gap-10 lg:grid-cols-[minmax(0,0.7fr)_minmax(0,1fr)] lg:gap-16")}>
            <h2 className="text-5xl leading-[0.92] sm:text-7xl">Preguntas que haríamos nosotros</h2>
            <Accordion type="single" collapsible defaultValue="0" className="border-t">
              {[...FAQ, ...PLAN_FAQ].map(([question, answer], index) => (
                <AccordionItem key={question} value={String(index)}>
                  <AccordionTrigger>{question}</AccordionTrigger>
                  <AccordionContent className="max-w-[62ch] text-muted-foreground">{answer}</AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </div>
        </section>

        <section className="bg-mango text-mango-foreground">
          <div className={cn(wrap, "flex flex-wrap items-end justify-between gap-8 py-16 lg:py-24")}>
            <h2 className="max-w-[13ch] text-6xl leading-[0.88] sm:text-8xl">Mira jugar a un equipo entero</h2>
            <Actions demo={demo} />
          </div>
        </section>
      </main>

      <footer className={cn(wrap, "flex flex-wrap items-center justify-between gap-x-8 gap-y-4 py-8 text-muted-foreground")}>
        <Logo className="text-xl" />
        <nav aria-label="Pie de página" className="flex flex-wrap gap-x-6 gap-y-2 font-medium">
          <Link to="/guia" className="hover:text-foreground">Guía de uso</Link>
          <a href="/api/v1/docs" className="hover:text-foreground">API</a>
          <Link to="/entrar" className="hover:text-foreground">Entrar</Link>
          <Link to="/crear" className="hover:text-foreground">Crear cuenta</Link>
        </nav>
      </footer>
    </div>
  );
}
