import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";

import { ErrorState } from "@/components/racha";
import { Skeleton } from "@/components/ui/skeleton";

export function PageLoading() {
  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 p-4 pt-8 sm:p-8" role="status" aria-label="Cargando">
      <Skeleton className="h-9 w-56" />
      <Skeleton className="h-44 w-full" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

export function ListLoading({ rows = 5, className = "h-14" }: { rows?: number; className?: string }) {
  return (
    <div className="space-y-2" role="status" aria-label="Cargando">
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className={`w-full ${className}`} />
      ))}
    </div>
  );
}

interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  loading?: ReactNode;
  /** Se muestra cuando la respuesta es una lista vacía. */
  empty?: ReactNode;
  children: (data: T) => ReactNode;
}

/** Cargando, error, vacío o datos. Si ya hay datos, un fallo al refrescar no los borra de la pantalla. */
export function QueryView<T>({ query, loading = <ListLoading />, empty, children }: QueryViewProps<T>) {
  if (query.data !== undefined) {
    if (empty && Array.isArray(query.data) && query.data.length === 0) return <>{empty}</>;
    return <>{children(query.data)}</>;
  }
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return <>{loading}</>;
}
