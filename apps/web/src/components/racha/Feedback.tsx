import type { ReactNode } from "react";
import { RotateCw, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { Icon } from "./Icon";

export interface PageHeaderProps { title: ReactNode; description?: ReactNode; actions?: ReactNode; className?: string }

export function PageHeader({ title, description, actions, className }: PageHeaderProps) {
  return (
    <header className={cn("mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-4 sm:mb-8", className)}>
      <div className="min-w-0">
        <h1 className="text-4xl leading-none sm:text-5xl">{title}</h1>
        {description && <p className="mt-2 max-w-[60ch] text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export interface EmptyStateProps { icon?: string; title: string; description?: ReactNode; action?: ReactNode; className?: string }

/** Un hueco del álbum esperando su lámina: qué falta y cómo llenarlo. */
export function EmptyState({ icon = "star", title, description, action, className }: EmptyStateProps) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      <div className="mb-5 grid h-24 w-[4.5rem] -rotate-3 place-items-center rounded-lg border-2 border-dashed border-foreground/25 bg-muted">
        <Icon name={icon} className="size-8 text-muted-foreground" />
      </div>
      <p className="font-display text-2xl font-bold leading-tight">{title}</p>
      {description && <p className="mt-1.5 max-w-[46ch] text-muted-foreground">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export interface ErrorStateProps { error: unknown; onRetry?: () => void; className?: string }

export function ErrorState({ error, onRetry, className }: ErrorStateProps) {
  const message = error instanceof Error && error.message ? error.message : "Revisa tu conexión e inténtalo de nuevo.";
  return (
    <div role="alert" className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      <TriangleAlert aria-hidden="true" className="mb-4 size-10 text-destructive" />
      <p className="font-display text-2xl font-bold leading-tight">No pudimos cargar esto</p>
      <p className="mt-1.5 max-w-[46ch] text-muted-foreground">{message}</p>
      {onRetry && (
        <Button variant="outline" className="mt-5" onClick={onRetry}>
          <RotateCw /> Reintentar
        </Button>
      )}
    </div>
  );
}
