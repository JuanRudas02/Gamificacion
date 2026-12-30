import { useState } from "react";

import { EmptyState, PageHeader, ProgressTrack, Sticker } from "@/components/racha";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { QueryView } from "@/features/states";
import { describeGoal, RARITIES, RARITY_LABEL, RARITY_PLURAL } from "@/features/vocabulary";
import type { Badge } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { useBadges } from "@/lib/queries";

export default function Album() {
  const query = useBadges();
  const [selected, setSelected] = useState<Badge | null>(null);
  return (
    <div className="space-y-8">
      <PageHeader title="Tu álbum" description="Cada hueco dice cómo se llena. Toca uno para ver cuánto te falta." />
      <QueryView
        query={query}
        loading={
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:grid-cols-6" role="status" aria-label="Cargando">
            {Array.from({ length: 12 }, (_, index) => (
              <Skeleton key={index} className="aspect-[3/4]" />
            ))}
          </div>
        }
        empty={
          <EmptyState
            icon="star"
            title="El álbum aún no tiene láminas"
            description="Cuando la gerencia publique la primera, aparecerá su hueco aquí."
          />
        }
      >
        {(badges) => (
          // A la gerencia también le llegan las desactivadas: en su álbum sólo cuentan si ya las ganó.
          <Pages badges={badges.filter((badge) => badge.is_active || badge.earned_at)} onSelect={setSelected} />
        )}
      </QueryView>
      {selected && <StickerDialog badge={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}

function Pages({ badges, onSelect }: { badges: Badge[]; onSelect: (badge: Badge) => void }) {
  const earned = badges.filter((badge) => badge.earned_at).length;
  return (
    <>
      <div className="max-w-md">
        <p className="mb-2 font-display text-3xl font-semibold tabular-nums">
          {earned} de {plural(badges.length, "lámina", "láminas")}
        </p>
        <ProgressTrack value={badges.length ? earned / badges.length : 0} tone="mango" />
      </div>
      {RARITIES.map((rarity) => {
        const group = badges.filter((badge) => badge.rarity === rarity);
        if (!group.length) return null;
        return (
          <section key={rarity}>
            <div className="mb-4 flex items-baseline justify-between border-b pb-2">
              <h2 className="font-display text-2xl font-semibold">{RARITY_PLURAL[rarity]}</h2>
              <span className="text-sm tabular-nums text-muted-foreground">
                {group.filter((badge) => badge.earned_at).length} de {group.length}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-4 lg:grid-cols-6">
              {group.map((badge) => (
                <Sticker key={badge.id} badge={badge} onClick={() => onSelect(badge)} />
              ))}
            </div>
          </section>
        );
      })}
    </>
  );
}

function StickerDialog({ badge, onClose }: { badge: Badge; onClose: () => void }) {
  const format = useFormat();
  const facts = [
    badge.bonus_points > 0 && `Suma ${plural(badge.bonus_points, "punto extra", "puntos extra")}.`,
    badge.earned_count > 0
      ? `${plural(badge.earned_count, "persona del equipo la tiene", "personas del equipo la tienen")}.`
      : "Nadie del equipo la tiene todavía.",
  ].filter(Boolean);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-md">
        <div className="flex justify-center pt-4">
          <Sticker badge={badge} size="lg" />
        </div>
        <DialogHeader>
          <DialogTitle>{badge.name}</DialogTitle>
          <DialogDescription>
            Lámina {RARITY_LABEL[badge.rarity].toLowerCase()}. {badge.description}
          </DialogDescription>
        </DialogHeader>
        {badge.earned_at ? (
          <p className="font-semibold">
            La ganaste el {format.date(badge.earned_at, { day: "numeric", month: "long", year: "numeric" })}.
          </p>
        ) : (
          <div>
            <div className="mb-1.5 flex justify-between gap-4 text-sm">
              <span className="font-semibold">
                Meta: {describeGoal(badge.metric, badge.event_type, badge.threshold, format.currency)}
              </span>
              <span className="tabular-nums">{Math.floor(badge.progress * 100)} %</span>
            </div>
            <ProgressTrack value={badge.progress} tone="mango" />
          </div>
        )}
        <p className="text-sm text-muted-foreground">{facts.join(" ")}</p>
      </DialogContent>
    </Dialog>
  );
}
