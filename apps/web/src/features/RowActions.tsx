import type { ReactNode } from "react";
import { Pencil, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Fila de administración: contenido a la izquierda; editar y eliminar a la derecha. */
export function AdminRow({
  name,
  children,
  onEdit,
  onRemove,
}: {
  name: string;
  children: ReactNode;
  onEdit: () => void;
  onRemove: () => void;
}) {
  return (
    <li className="flex items-center gap-3 px-4 py-4 sm:gap-5 sm:px-5">
      <div className="min-w-0 flex-1">{children}</div>
      <div className="flex shrink-0">
        <Button variant="ghost" size="icon" onClick={onEdit} aria-label={`Editar ${name}`}>
          <Pencil />
        </Button>
        <Button variant="ghost" size="icon" onClick={onRemove} aria-label={`Eliminar ${name}`}>
          <Trash2 />
        </Button>
      </div>
    </li>
  );
}
