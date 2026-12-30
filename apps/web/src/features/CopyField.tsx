import { useRef, useState } from "react";
import { Check, Copy } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** Texto para copiar. Si el navegador no deja usar el portapapeles, queda seleccionado para copiarlo a mano. */
export function CopyField({ label, value }: { label: string; value: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [state, setState] = useState<"idle" | "copied" | "manual">("idle");
  const copy = async () => {
    input.current?.select();
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("manual");
    }
  };
  return (
    <div className="space-y-2">
      <label className="block space-y-2 text-sm font-medium">
        <span>{label}</span>
        <Input ref={input} readOnly value={value} onFocus={(event) => event.target.select()} className="font-mono text-sm" />
      </label>
      <Button type="button" className="w-full" onClick={copy}>
        {state === "copied" ? <Check /> : <Copy />}
        {state === "copied" ? "Copiado" : "Copiar"}
      </Button>
      <p role="status" className="text-sm text-muted-foreground">
        {state === "manual" && "Tu navegador no permitió copiar. Ya está seleccionado: cópialo con el teclado."}
      </p>
    </div>
  );
}
