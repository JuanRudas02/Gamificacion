import { useRef, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";

interface ConfirmDialogProps<Result> {
  title: string;
  description: ReactNode;
  confirmLabel: string;
  destructive?: boolean;
  success?: string;
  action: () => Promise<Result>;
  onDone?: (result: Result) => void;
  onClose: () => void;
}

/** Pide confirmación y se queda abierto si la acción falla, mostrando por qué. */
export function ConfirmDialog<Result>(props: ConfirmDialogProps<Result>) {
  const { title, description, confirmLabel, destructive, success, action, onDone, onClose } = props;
  const { mutate, isPending, error } = useMutation({
    mutationFn: action,
    onSuccess: (result) => {
      if (success) toast.success(success);
      onClose();
      onDone?.(result);
    },
  });
  // `isPending` llega a la pantalla un instante después: sin esto, un doble clic canjea dos veces.
  const busy = useRef(false);
  const confirm = () => {
    if (busy.current) return;
    busy.current = true;
    mutate(undefined, { onSettled: () => (busy.current = false) });
  };
  return (
    <AlertDialog open onOpenChange={(open) => !open && !isPending && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          <AlertDialogDescription asChild>
            <div>{description}</div>
          </AlertDialogDescription>
        </AlertDialogHeader>
        {error && (
          <p role="alert" className="text-sm font-medium text-destructive">
            {error.message}
          </p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={isPending}>Cancelar</AlertDialogCancel>
          <Button variant={destructive ? "destructive" : "default"} disabled={isPending} onClick={confirm}>
            {isPending ? "Un momento…" : confirmLabel}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
