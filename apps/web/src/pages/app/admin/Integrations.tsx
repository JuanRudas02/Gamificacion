import { useState, type ReactNode } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ExternalLink, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { EmptyState, PageHeader } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ActivityDialog } from "@/features/ActivityDialog";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { CopyField } from "@/features/CopyField";
import { TextField } from "@/features/fields";
import { FormDialog } from "@/features/FormDialog";
import { QuickLinks } from "@/features/QuickLinks";
import { ListLoading, QueryView } from "@/features/states";
import { eventLabel, sourceLabel } from "@/features/vocabulary";
import { api, type ApiKey, type CrmConnection, type EventRow, type Webhook } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { requiredText } from "@/lib/forms";
import { useAction, useApiKeys, useCrm, useEvents, useWebhooks } from "@/lib/queries";
import { useMe } from "@/lib/session";

const TABS = ["rapidas", "crm", "api", "avisos", "registro"];

export default function Integrations() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab");
  const [testing, setTesting] = useState(false);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Integraciones"
        description="De dónde llega la actividad de tu equipo."
        actions={<Button onClick={() => setTesting(true)}>Enviar evento de prueba</Button>}
      />
      <Tabs
        value={requested && TABS.includes(requested) ? requested : "rapidas"}
        onValueChange={(value) => setParams({ tab: value }, { replace: true })}
      >
        <div className="no-scrollbar -mx-1 overflow-x-auto px-1 pb-1">
          <TabsList>
            <TabsTrigger value="rapidas">Conexión rápida</TabsTrigger>
            <TabsTrigger value="crm">CRM</TabsTrigger>
            <TabsTrigger value="api">API</TabsTrigger>
            <TabsTrigger value="avisos">Webhooks</TabsTrigger>
            <TabsTrigger value="registro">Registro</TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="rapidas" className="mt-6">
          <QuickLinks />
        </TabsContent>
        <TabsContent value="crm" className="mt-6">
          <Crm />
        </TabsContent>
        <TabsContent value="api" className="mt-6">
          <Keys />
        </TabsContent>
        <TabsContent value="avisos" className="mt-6">
          <Webhooks />
        </TabsContent>
        <TabsContent value="registro" className="mt-6">
          <EventLog />
        </TabsContent>
      </Tabs>
      {testing && <ActivityDialog title="Enviar evento de prueba" onClose={() => setTesting(false)} />}
    </div>
  );
}

const useIsOwner = () => useMe().member.role === "owner";

function OwnerOnly({ what }: { what: string }) {
  return (
    <EmptyState
      icon="shield"
      title="Sólo para Dirección"
      description={`Pídele a quien tiene ese rol que administre ${what}. Tú puedes seguir viendo el registro de eventos.`}
    />
  );
}

/* ---------- CRM ---------- */

const PROVIDERS: Record<CrmConnection["provider"], { name: string; token: string; steps: ReactNode }> = {
  hubspot: {
    name: "HubSpot",
    token: "Token de acceso",
    steps: "En HubSpot, crea una aplicación privada con permiso para leer negocios, reuniones, llamadas y propietarios. Copia su token de acceso.",
  },
  pipedrive: {
    name: "Pipedrive",
    token: "Token de API",
    steps: "En Pipedrive, abre tus preferencias personales, entra a API y copia tu token.",
  },
};

function Crm() {
  const query = useCrm();
  return (
    <>
      <p className="mb-4 max-w-[65ch] text-muted-foreground">
        Racha sólo lee tu CRM. Lo nuevo llega más o menos en un minuto mientras la Arena está abierta; sin ella, en la
        siguiente sincronización programada o cuando la pidas aquí.
      </p>
      <QueryView query={query} loading={<ListLoading rows={2} className="h-28" />}>
        {(connections) => (
          <ul className="grid gap-4 lg:grid-cols-2">
            {connections.map((connection) => (
              <CrmCard key={connection.provider} connection={connection} />
            ))}
          </ul>
        )}
      </QueryView>
    </>
  );
}

function CrmCard({ connection }: { connection: CrmConnection }) {
  const format = useFormat();
  const owner = useIsOwner();
  const [open, setOpen] = useState<"connect" | "disconnect" | null>(null);
  const { provider, connected } = connection;
  const { name } = PROVIDERS[provider];
  const sync = useAction(() => api.integrations.syncCrm(provider), {
    success: ({ imported, scored, unmatched }) =>
      imported === 0
        ? `${name} no tiene nada nuevo.`
        : `${plural(imported, "actividad nueva", "actividades nuevas")}: ${scored} con puntos, ${unmatched} sin dueño.`,
  });
  const failed = connected && connection.status === "error";
  return (
    <li className="flex flex-col gap-4 rounded-lg border bg-card p-5">
      <div>
        <h2 className="font-display text-2xl font-semibold">{name}</h2>
        <p className={`text-sm ${failed ? "font-semibold text-destructive" : "text-muted-foreground"}`}>
          {!connected
            ? "Sin conectar"
            : failed
              ? connection.last_error || "La última sincronización falló."
              : connection.last_synced_at
                ? `Conectado. Última sincronización: ${format.relative(connection.last_synced_at)}`
                : "Conectado. Aún no se ha sincronizado."}
        </p>
      </div>
      <div className="mt-auto flex flex-wrap gap-2">
        {connected && (
          <Button variant="outline" onClick={() => sync.mutate(undefined)} disabled={sync.isPending}>
            <RefreshCw className={sync.isPending ? "animate-spin" : undefined} />
            {sync.isPending ? "Sincronizando…" : "Sincronizar ahora"}
          </Button>
        )}
        {owner && (!connected || failed) && (
          <Button onClick={() => setOpen("connect")}>{connected ? "Cambiar token" : `Conectar ${name}`}</Button>
        )}
        {owner && connected && (
          <Button variant="ghost" onClick={() => setOpen("disconnect")}>
            Desconectar
          </Button>
        )}
        {!owner && !connected && (
          <p className="text-sm text-muted-foreground">Alguien con el rol Dirección puede conectarlo.</p>
        )}
      </div>
      {open === "connect" && <ConnectDialog provider={provider} onClose={() => setOpen(null)} />}
      {open === "disconnect" && (
        <ConfirmDialog
          title={`¿Desconectar ${name}?`}
          description="Borramos el token y dejamos de leer tu CRM. Los puntos ya ganados se conservan."
          confirmLabel="Desconectar"
          destructive
          success={`${name} desconectado`}
          action={() => api.integrations.disconnectCrm(provider)}
          onClose={() => setOpen(null)}
        />
      )}
    </li>
  );
}

const tokenSchema = z.object({ token: requiredText("Pega el token", 1000) });

function ConnectDialog({ provider, onClose }: { provider: CrmConnection["provider"]; onClose: () => void }) {
  const { name, token, steps } = PROVIDERS[provider];
  const form = useForm<z.infer<typeof tokenSchema>>({ resolver: zodResolver(tokenSchema), defaultValues: { token: "" } });
  return (
    <FormDialog
      title={`Conectar ${name}`}
      description={steps}
      form={form}
      submitLabel="Conectar"
      success={`${name} conectado`}
      action={(values) => api.integrations.connectCrm(provider, values.token)}
      onClose={onClose}
    >
      <TextField
        control={form.control}
        name="token"
        label={token}
        type="password"
        autoComplete="new-password"
        hint="Lo probamos con tu CRM y lo guardamos cifrado."
      />
    </FormDialog>
  );
}

/* ---------- Secretos que se ven una vez ---------- */

function SecretDialog(props: { title: string; label: string; value: string; hint: string; onClose: () => void }) {
  const { title, label, value, hint, onClose } = props;
  return (
    // Sin cierre accidental: al salir ya no hay forma de volver a ver el valor.
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent onInteractOutside={(event) => event.preventDefault()}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>Cópialo y guárdalo ahora: no volveremos a mostrarlo. {hint}</DialogDescription>
        </DialogHeader>
        <CopyField label={label} value={value} />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Ya lo guardé
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ---------- Llaves de API ---------- */

const keySchema = z.object({ name: requiredText("Ponle un nombre", 80) });

function Keys() {
  const format = useFormat();
  const owner = useIsOwner();
  const query = useApiKeys(owner);
  const [creating, setCreating] = useState(false);
  const [secret, setSecret] = useState<string | null>(null);
  const [removing, setRemoving] = useState<ApiKey | null>(null);
  const form = useForm<z.infer<typeof keySchema>>({ resolver: zodResolver(keySchema), defaultValues: { name: "" } });
  const create = (
    <Button
      onClick={() => {
        form.reset();
        setCreating(true);
      }}
    >
      <Plus />
      Crear llave
    </Button>
  );
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[60ch] text-muted-foreground">
          Para conectar cualquier otro sistema. Tu equipo técnico envía cada actividad a la API y los puntos suman en el acto.{" "}
          <a
            href="/api/v1/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 font-semibold text-primary underline underline-offset-4"
          >
            Ver la documentación
            <ExternalLink className="size-3.5" aria-label="(se abre en otra pestaña)" />
          </a>
        </p>
        {owner && create}
      </div>
      {!owner ? (
        <OwnerOnly what="las llaves de la API" />
      ) : (
        <QueryView
          query={query}
          loading={<ListLoading rows={2} />}
          empty={
            <EmptyState icon="zap" title="Aún no hay llaves" description="Crea una por cada sistema que vayas a conectar." />
          }
        >
          {(keys) => (
            <ul className="divide-y rounded-lg border bg-card">
              {keys.map((key) => (
                <li key={key.id} className="flex items-center justify-between gap-4 px-5 py-4">
                  <div className="min-w-0">
                    <p className="font-semibold">{key.name}</p>
                    <p className="text-sm text-muted-foreground">
                      <code>{key.prefix}…</code>
                      {" · "}
                      {key.last_used_at ? `Usada ${format.relative(key.last_used_at)}` : "Sin usar"}
                      {" · "}
                      Creada el {format.date(key.created_at)}
                    </p>
                  </div>
                  <Button variant="ghost" size="icon" aria-label={`Eliminar la llave ${key.name}`} onClick={() => setRemoving(key)}>
                    <Trash2 />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </QueryView>
      )}
      {creating && (
        <FormDialog
          title="Crear llave de API"
          form={form}
          submitLabel="Crear llave"
          action={(values) => api.integrations.createKey(values.name)}
          onDone={(created) => {
            setCreating(false);
            setSecret(created.key);
          }}
          onClose={() => setCreating(false)}
        >
          <TextField
            control={form.control}
            name="name"
            label="Nombre"
            placeholder="ERP de facturación"
            hint="Para reconocer qué sistema la usa."
          />
        </FormDialog>
      )}
      {secret && (
        <SecretDialog
          title="Tu llave nueva"
          label="Llave de API"
          value={secret}
          hint="Va en la cabecera X-API-Key."
          onClose={() => setSecret(null)}
        />
      )}
      {removing && (
        <ConfirmDialog
          title={`¿Eliminar la llave “${removing.name}”?`}
          description="El sistema que la usa deja de poder enviar actividades de inmediato."
          confirmLabel="Eliminar llave"
          destructive
          success="Llave eliminada"
          action={() => api.integrations.removeKey(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </>
  );
}

/* ---------- Webhooks ---------- */

const webhookSchema = z.object({
  url: z
    .string()
    .trim()
    .url("Escribe la dirección completa")
    .startsWith("https://", "Debe empezar por https://")
    .max(500, "Usa máximo 500 caracteres"),
});

const delivered = (status: number | null) => status !== null && status >= 200 && status < 300;

function Webhooks() {
  const format = useFormat();
  const owner = useIsOwner();
  const query = useWebhooks(owner);
  const [creating, setCreating] = useState(false);
  const [secret, setSecret] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Webhook | null>(null);
  const form = useForm<z.infer<typeof webhookSchema>>({ resolver: zodResolver(webhookSchema), defaultValues: { url: "" } });
  const test = useAction((webhook: Webhook) => api.integrations.testWebhook(webhook.id), {
    onSuccess: ({ last_status }) => {
      if (delivered(last_status)) toast.success("Tu sistema recibió el aviso de prueba.");
      else toast.error(last_status ? `Tu sistema respondió con el código ${last_status}.` : "Tu sistema no respondió.");
    },
  });
  if (!owner) return <OwnerOnly what="los webhooks" />;
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[60ch] text-muted-foreground">
          Racha avisa a otro sistema cuando alguien suma puntos, gana una lámina, sube de nivel, cumple una misión o canjea un
          premio.
        </p>
        <Button
          onClick={() => {
            form.reset();
            setCreating(true);
          }}
        >
          <Plus />
          Agregar webhook
        </Button>
      </div>
      <QueryView
        query={query}
        loading={<ListLoading rows={2} />}
        empty={
          <EmptyState
            icon="send"
            title="Aún no hay webhooks"
            description="Agrega la dirección de un sistema tuyo para recibir lo que pasa en el juego."
          />
        }
      >
        {(webhooks) => (
          <ul className="divide-y rounded-lg border bg-card">
            {webhooks.map((webhook) => (
              <li key={webhook.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <div className="min-w-0 flex-1 basis-60">
                  <p className="break-all font-semibold">{webhook.url}</p>
                  <p className="text-sm text-muted-foreground">
                    {!webhook.last_delivery_at && webhook.last_status === null
                      ? "Sin envíos todavía"
                      : [
                          delivered(webhook.last_status)
                            ? "Último envío recibido"
                            : `Último envío con error${webhook.last_status ? ` (${webhook.last_status})` : ""}`,
                          webhook.last_delivery_at && format.relative(webhook.last_delivery_at),
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                    {!webhook.is_active && " · En pausa"}
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={test.isPending && test.variables?.id === webhook.id}
                  onClick={() => test.mutate(webhook)}
                >
                  Probar
                </Button>
                <Button variant="ghost" size="icon" aria-label={`Eliminar ${webhook.url}`} onClick={() => setRemoving(webhook)}>
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </QueryView>
      {creating && (
        <FormDialog
          title="Agregar webhook"
          form={form}
          submitLabel="Agregar"
          action={(values) => api.integrations.createWebhook(values.url)}
          onDone={(created) => {
            setCreating(false);
            setSecret(created.secret);
          }}
          onClose={() => setCreating(false)}
        >
          <TextField control={form.control} name="url" label="Dirección" type="url" placeholder="https://tu-sistema.com/racha" />
        </FormDialog>
      )}
      {secret && (
        <SecretDialog
          title="Webhook agregado"
          label="Secreto de firma"
          value={secret}
          hint="Sirve para comprobar que cada aviso viene de Racha."
          onClose={() => setSecret(null)}
        />
      )}
      {removing && (
        <ConfirmDialog
          title="¿Eliminar este webhook?"
          description={<span className="break-all">{removing.url} deja de recibir avisos.</span>}
          confirmLabel="Eliminar webhook"
          destructive
          success="Webhook eliminado"
          action={() => api.integrations.removeWebhook(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </>
  );
}

/* ---------- Registro ---------- */

const ALL = "all";
const EVENT_STATUS: Record<EventRow["status"], string> = {
  scored: "Dio puntos",
  no_rule: "Sin regla que la premie",
  unmatched: "Sin dueño",
};
const PAGE = 50;
const MAX = 200;

function EventLog() {
  const format = useFormat();
  const [status, setStatus] = useState<EventRow["status"] | typeof ALL>(ALL);
  const [limit, setLimit] = useState(PAGE);
  const query = useEvents(status === ALL ? undefined : status, limit);
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[60ch] text-muted-foreground">Todo lo que ha llegado y qué hizo Racha con cada cosa.</p>
        <Select
          value={status}
          onValueChange={(value) => {
            setStatus(value as typeof status);
            setLimit(PAGE);
          }}
        >
          <SelectTrigger className="w-full sm:w-60" aria-label="Filtrar por resultado">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los resultados</SelectItem>
            {Object.entries(EVENT_STATUS).map(([value, label]) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <QueryView
        query={query}
        loading={<ListLoading rows={8} />}
        empty={
          <EmptyState
            icon="activity"
            title={status === ALL ? "Todavía no ha llegado nada" : "Nada con ese resultado"}
            description={
              status === ALL ? "Conecta tu CRM o envía un evento de prueba para ver cómo queda." : "Prueba con otro filtro."
            }
          />
        }
      >
        {(events) => (
          <>
            <ul className="divide-y rounded-lg border bg-card">
              {events.map((event) => (
                <li key={event.id} className="flex items-start justify-between gap-4 px-5 py-3">
                  <div className="min-w-0">
                    <p className="break-words font-semibold">
                      {[eventLabel(event.type), event.title].filter(Boolean).join(": ")}
                      {event.amount ? ` (${format.money(event.amount)})` : ""}
                    </p>
                    <p className="break-words text-sm text-muted-foreground">
                      {[event.player?.name ?? (event.player_email || "Sin correo"), sourceLabel(event.source), format.dateTime(event.occurred_at)].join(" · ")}
                    </p>
                  </div>
                  <p
                    className={`shrink-0 text-right text-sm ${
                      event.status === "scored"
                        ? "font-display text-xl font-bold tabular-nums"
                        : event.status === "unmatched"
                          ? "font-semibold text-destructive"
                          : "text-muted-foreground"
                    }`}
                  >
                    {event.status === "scored" ? `+${format.number(event.points)}` : EVENT_STATUS[event.status]}
                  </p>
                </li>
              ))}
            </ul>
            {events.length === limit && limit < MAX && (
              <Button variant="outline" className="mt-4" onClick={() => setLimit(MAX)}>
                Ver más
              </Button>
            )}
          </>
        )}
      </QueryView>
    </>
  );
}
