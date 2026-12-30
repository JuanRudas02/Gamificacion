import { Check } from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { IN_EVERY_PLAN, PLANS, type Plan } from "./plan-data";

export function Plans() {
  return (
    <>
      <div className="grid items-end gap-6 lg:grid-cols-2">
        <h2 className="text-5xl leading-[0.92] sm:text-7xl">Pagas por tamaño, no por jugar</h2>
        <p className="max-w-[52ch] text-lg text-muted-foreground lg:justify-self-end">
          Todos los planes traen el juego completo. Equipo y Liga empiezan con 30 días de prueba, sin tarjeta. Subes cuando tu equipo crece.
        </p>
      </div>
      <ul className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PLANS.map((plan) => (
          <PlanCard key={plan.name} {...plan} />
        ))}
      </ul>
      <p className="mt-5 text-sm text-muted-foreground">
        Precios al mes, más IVA si aplica. Pagando el año, pagas 10 meses. Los premios los pone tu empresa. ¿Más de 100 vendedores? Se cotiza.
      </p>
      <h3 className="mt-12 text-3xl leading-none">En todos los planes</h3>
      <ul className="mt-5 grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
        {IN_EVERY_PLAN.map((item) => (
          <Item key={item}>{item}</Item>
        ))}
      </ul>
    </>
  );
}

function PlanCard({ name, phrase, cop, usd, sellers, connections, extras, action, featured }: Plan) {
  return (
    <li className={cn("flex flex-col rounded-xl border p-6", featured ? "border-primary bg-primary text-white" : "bg-card")}>
      <h3 className="text-3xl leading-none">{name}</h3>
      <p className={cn("mt-2 min-h-12", featured ? "text-white/85" : "text-muted-foreground")}>{phrase}</p>
      <p className="mt-5 font-display text-5xl font-bold leading-none tabular-nums">${formatNumber(cop)}</p>
      <p className={cn("mt-1.5 text-sm", featured ? "text-white/80" : "text-muted-foreground")}>
        {cop ? `COP al mes · USD ${usd} fuera de Colombia` : "Siempre"}
      </p>
      <ul className="mt-6 space-y-2.5">
        <Item className="font-semibold">{sellers}</Item>
        <Item className="font-semibold">{connections}</Item>
        {extras.map((extra) => (
          <Item key={extra}>{extra}</Item>
        ))}
      </ul>
      <div className="mt-auto pt-7">
        <Button asChild variant={featured ? "outline" : "default"} className={cn("w-full", featured && "border-transparent bg-mango text-mango-foreground hover:bg-mango/90")}>
          <Link to="/crear" aria-label={`${action}: plan ${name}`}>{action}</Link>
        </Button>
      </div>
    </li>
  );
}

function Item({ children, className }: { children: string; className?: string }) {
  return (
    <li className={cn("flex gap-2.5", className)}>
      <Check aria-hidden="true" className="mt-1 size-4 shrink-0" />
      <span>{children}</span>
    </li>
  );
}
