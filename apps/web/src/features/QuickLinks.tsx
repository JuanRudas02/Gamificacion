import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { CopyField } from "@/features/CopyField";
import { FIELDS, n8nNode, sampleBody, TOOLS } from "@/features/quick-links";
import { ListLoading, QueryView } from "@/features/states";
import { EVENT_TYPES } from "@/features/vocabulary";
import { api, type InboundHook } from "@/lib/api";
import { useFormat } from "@/lib/format";
import { useAction, useHooks } from "@/lib/queries";
import { useMe } from "@/lib/session";

/** Enlaces para GoHighLevel, n8n, Zapier y Make. */
export function QuickLinks() {
  const query = useHooks();
  return (
    <>
      <p className="mb-4 max-w-[65ch] text-muted-foreground">
        Crea un enlace, pégalo en la herramienta que ya usas y cada venta o actividad suma apenas llega. No hay que programar.
      </p>
      <QueryView query={query} loading={<ListLoading rows={4} className="h-28" />}>
        {(hooks) => (
          <ul className="grid gap-4 lg:grid-cols-2">
            {hooks.map((hook) => (
              <ToolCard key={hook.provider} hook={hook} />
            ))}
          </ul>
        )}
      </QueryView>
    </>
  );
}

function HookStatus({ hook }: { hook: InboundHook }) {
  const format = useFormat();
  if (!hook.connected) return <p className="text-sm text-muted-foreground">Sin conectar</p>;
  if (!hook.last_received_at) return <p className="text-sm text-muted-foreground">Enlace listo. Aún no llega nada.</p>;
  const when = format.relative(hook.last_received_at);
  return hook.last_error ? (
    <p className="break-words text-sm font-semibold text-destructive">
      Lo último ({when}) no entró: {hook.last_error}
    </p>
  ) : (
    <p className="text-sm font-semibold text-success">Funcionando. Último dato recibido: {when}</p>
  );
}

function ToolCard({ hook }: { hook: InboundHook }) {
  const owner = useMe().member.role === "owner";
  const [open, setOpen] = useState<"steps" | "rotate" | "remove" | null>(null);
  const { name, summary } = TOOLS[hook.provider];
  const create = useAction(() => api.integrations.createHook(hook.provider), { onSuccess: () => setOpen("steps") });
  return (
    <li className="flex flex-col gap-4 rounded-lg border bg-card p-5">
      <div className="space-y-1">
        <h2 className="font-display text-2xl font-semibold">{name}</h2>
        <p className="text-sm">{summary}</p>
        <HookStatus hook={hook} />
      </div>
      <div className="mt-auto flex flex-wrap gap-2">
        {!owner ? (
          !hook.connected && <p className="text-sm text-muted-foreground">Alguien con el rol Dirección puede conectarlo.</p>
        ) : hook.connected ? (
          <>
            {hook.path && <Button onClick={() => setOpen("steps")}>Ver enlace y pasos</Button>}
            <Button variant="outline" onClick={() => setOpen("rotate")}>
              Cambiar enlace
            </Button>
            <Button variant="ghost" onClick={() => setOpen("remove")}>
              Desconectar
            </Button>
          </>
        ) : (
          <Button onClick={() => create.mutate(undefined)} disabled={create.isPending}>
            {create.isPending ? "Creando…" : `Conectar ${name}`}
          </Button>
        )}
      </div>
      {open === "steps" && hook.path && <StepsDialog hook={hook} path={hook.path} onClose={() => setOpen(null)} />}
      {open === "rotate" && (
        <ConfirmDialog
          title={`¿Cambiar el enlace de ${name}?`}
          description="El actual deja de funcionar de inmediato: tendrás que pegar el nuevo en cada flujo. Hazlo si alguien ajeno lo vio."
          confirmLabel="Cambiar enlace"
          destructive
          success="Enlace nuevo listo"
          action={() => api.integrations.createHook(hook.provider)}
          onClose={() => setOpen(null)}
        />
      )}
      {open === "remove" && (
        <ConfirmDialog
          title={`¿Desconectar ${name}?`}
          description="El enlace deja de funcionar. Los puntos ya ganados se conservan."
          confirmLabel="Desconectar"
          destructive
          success={`${name} desconectado`}
          action={() => api.integrations.removeHook(hook.provider)}
          onClose={() => setOpen(null)}
        />
      )}
    </li>
  );
}

function StepsDialog({ hook, path, onClose }: { hook: InboundHook; path: string; onClose: () => void }) {
  const { provider } = hook;
  const { name, steps, note } = TOOLS[provider];
  const [type, setType] = useState(EVENT_TYPES[0].type);
  const url = `${window.location.origin}${path}/${type}`;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Conectar {name}</DialogTitle>
          <DialogDescription>El enlace es secreto: quien lo tenga puede registrar actividad en tu equipo.</DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <Label htmlFor="hook-type">¿Qué quieres registrar?</Label>
          <Select value={type} onValueChange={setType}>
            <SelectTrigger id="hook-type">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {EVENT_TYPES.map((item) => (
                <SelectItem key={item.type} value={item.type}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {/* La clave reinicia el «Copiado» al cambiar de actividad. */}
        {provider === "n8n" ? (
          <CopyField key={url} label="Nodo para pegar en n8n" value={n8nNode(url)} />
        ) : (
          <CopyField key={url} label="Enlace" value={url} />
        )}
        <ol className="list-decimal space-y-2 pl-5 text-sm">
          {steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        {provider !== "gohighlevel" && (
          <dl className="space-y-1 text-sm">
            {FIELDS.map(([field, meaning]) => (
              <div key={field}>
                <dt className="inline font-mono font-semibold">{field}</dt>
                <dd className="inline text-muted-foreground">: {meaning}</dd>
              </div>
            ))}
          </dl>
        )}
        {(provider === "make" || provider === "webhook") && <CopyField label="Ejemplo del contenido" value={sampleBody()} />}
        {note && <p className="text-sm text-muted-foreground">{note}</p>}
        <div role="status" className="border-t pt-4">
          <HookStatus hook={hook} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
