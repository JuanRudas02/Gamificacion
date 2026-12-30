import { useEffect, useRef, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import type { FieldValues, UseFormReturn } from "react-hook-form";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Form } from "@/components/ui/form";

interface FormDialogProps<Input extends FieldValues, Output extends FieldValues, Result> {
  title: string;
  description?: ReactNode;
  form: UseFormReturn<Input, unknown, Output>;
  action: (values: Output) => Promise<Result>;
  submitLabel?: string;
  success?: string;
  /** Qué sigue al guardar. Si no se indica, se cierra. */
  onDone?: (result: Result) => void;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Formulario en un diálogo. Se monta al abrir, así cada apertura arranca con los valores vigentes.
 * El error del servidor se muestra junto al botón, sin perder lo escrito.
 */
export function FormDialog<Input extends FieldValues, Output extends FieldValues, Result>({
  title,
  description,
  form,
  action,
  submitLabel = "Guardar",
  success,
  onDone,
  onClose,
  children,
}: FormDialogProps<Input, Output, Result>) {
  const { mutate, isPending, error, reset } = useMutation({
    mutationFn: action,
    onSuccess: (result) => {
      if (success) toast.success(success);
      if (onDone) onDone(result);
      else onClose();
    },
  });

  // `isPending` llega a la pantalla un instante después: sin esto, un doble clic guarda dos veces.
  const busy = useRef(false);
  const submit = (values: Output) => {
    if (busy.current) return;
    busy.current = true;
    mutate(values, { onSettled: () => (busy.current = false) });
  };

  // Un error del servidor deja de ser cierto en cuanto se corrige algo.
  useEffect(() => {
    const subscription = form.watch(() => reset());
    return () => subscription.unsubscribe();
  }, [form, reset]);

  return (
    <Dialog open onOpenChange={(open) => !open && !isPending && onClose()}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription className={description ? undefined : "sr-only"}>{description ?? title}</DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form noValidate className="space-y-5" onSubmit={form.handleSubmit(submit)}>
            {children}
            {error && (
              <p role="alert" className="text-sm font-medium text-destructive">
                {error.message}
              </p>
            )}
            <DialogFooter className="gap-2 sm:space-x-0">
              <Button type="button" variant="outline" onClick={onClose} disabled={isPending}>
                Cancelar
              </Button>
              <Button type="submit" disabled={isPending}>
                {isPending ? "Guardando…" : submitLabel}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
