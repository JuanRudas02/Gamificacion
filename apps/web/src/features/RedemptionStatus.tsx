import { Check, Clock, Undo2, type LucideIcon } from "lucide-react";

import type { Redemption } from "@/lib/api";

const STATUS: Record<Redemption["status"], { label: string; icon: LucideIcon; tone: string }> = {
  pending: { label: "Por entregar", icon: Clock, tone: "text-foreground" },
  delivered: { label: "Entregado", icon: Check, tone: "text-success" },
  rejected: { label: "Rechazado, monedas devueltas", icon: Undo2, tone: "text-muted-foreground" },
};

export function RedemptionStatus({ status }: { status: Redemption["status"] }) {
  const { label, icon: Glyph, tone } = STATUS[status];
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${tone}`}>
      <Glyph className="size-4" aria-hidden />
      {label}
    </span>
  );
}
