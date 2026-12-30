import { useEffect, useRef, useState } from "react";
import { Send } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { CopyField } from "@/features/CopyField";
import { api } from "@/lib/api";
import { useAction, useTelegram } from "@/lib/queries";

/** Invita a recibir los puntos en el celular. No aparece si Racha no tiene bot. */
export function TelegramCard() {
  const [url, setUrl] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const { data } = useTelegram(url !== null);
  const link = useAction(api.telegram.link, { onSuccess: (created) => setUrl(created.url) });
  const connected = data?.connected ?? false;

  const waiting = useRef(false);
  waiting.current = url !== null;
  useEffect(() => {
    if (!connected || !waiting.current) return;
    setUrl(null);
    toast.success("Telegram conectado. Tus puntos te llegan al celular.");
  }, [connected]);

  if (!data?.available) return null;
  return (
    <section aria-label="Avisos por Telegram" className="flex flex-wrap items-center gap-x-5 gap-y-3 rounded-lg border bg-card p-5">
      <Send aria-hidden="true" className="size-6 shrink-0 text-primary" />
      <div className="min-w-0 flex-1 basis-60">
        <h2 className="font-display text-xl font-semibold">
          {connected ? "Avisos por Telegram activos" : "Recibe tus puntos en el celular"}
        </h2>
        <p className="text-sm text-muted-foreground">
          {connected
            ? "Te escribimos cuando ganas algo, y cada mañana un resumen."
            : "Te avisamos por Telegram, gratis, cuando ganas una venta, una lámina o una misión."}
        </p>
      </div>
      {connected ? (
        <Button variant="ghost" onClick={() => setLeaving(true)}>
          Desconectar
        </Button>
      ) : (
        <Button onClick={() => link.mutate(undefined)} disabled={link.isPending}>
          {link.isPending ? "Preparando…" : "Conectar Telegram"}
        </Button>
      )}
      {url && (
        <Dialog open onOpenChange={(open) => !open && setUrl(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Conectar Telegram</DialogTitle>
              <DialogDescription>Abre el chat de Racha y toca «Iniciar». Necesitas tener Telegram instalado.</DialogDescription>
            </DialogHeader>
            <Button asChild size="lg">
              <a href={url} target="_blank" rel="noreferrer">
                Abrir Telegram
              </a>
            </Button>
            <CopyField label="O copia tu enlace para abrirlo en el celular" value={url} />
            <p role="status" className="text-sm text-muted-foreground">
              Esperando a que toques «Iniciar»… El enlace es sólo tuyo y vence en 30 minutos.
            </p>
          </DialogContent>
        </Dialog>
      )}
      {leaving && (
        <ConfirmDialog
          title="¿Dejar de recibir avisos?"
          description="Sigues sumando puntos igual. Puedes volver a conectarte cuando quieras."
          confirmLabel="Desconectar"
          success="Telegram desconectado"
          action={api.telegram.disconnect}
          onClose={() => setLeaving(false)}
        />
      )}
    </section>
  );
}
