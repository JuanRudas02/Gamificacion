import { useState } from "react";

import { EmptyState, Icon, PageHeader, Points } from "@/components/racha";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ConfirmDialog } from "@/features/ConfirmDialog";
import { RedemptionStatus } from "@/features/RedemptionStatus";
import { ListLoading, QueryView } from "@/features/states";
import { api, type Reward } from "@/lib/api";
import { plural, useFormat } from "@/lib/format";
import { useDashboard, useMyRedemptions, useRewards } from "@/lib/queries";

export default function Rewards() {
  const format = useFormat();
  const rewards = useRewards();
  const dashboard = useDashboard();
  const redemptions = useMyRedemptions();
  const [chosen, setChosen] = useState<Reward | null>(null);
  const coins = dashboard.data?.coins;

  return (
    <div className="space-y-10">
      <PageHeader
        title="Premios"
        description="Cada punto que ganas te da una moneda. Canjear no te baja en el ranking."
        actions={
          <div className="rounded-lg border bg-card px-4 py-2">
            <p className="text-xs text-muted-foreground">Tienes</p>
            {coins === undefined ? <Skeleton className="h-7 w-24" /> : <Points value={coins} kind="coins" size="md" />}
          </div>
        }
      />

      <QueryView
        query={rewards}
        loading={
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" role="status" aria-label="Cargando">
            <Skeleton className="h-52" />
            <Skeleton className="h-52" />
            <Skeleton className="h-52" />
          </div>
        }
        empty={
          <EmptyState
            icon="gift"
            title="Aún no hay premios"
            description="Sigue juntando monedas: cuando la gerencia publique premios, podrás canjearlos."
          />
        }
      >
        {(items) => (
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((reward) => (
              <RewardCard key={reward.id} reward={reward} coins={coins} onRedeem={() => setChosen(reward)} />
            ))}
          </ul>
        )}
      </QueryView>

      <section>
        <h2 className="mb-4 font-display text-2xl font-semibold">Mis canjes</h2>
        <QueryView
          query={redemptions}
          loading={<ListLoading rows={2} />}
          empty={
            <EmptyState icon="gift" title="Todavía no has canjeado nada" description="Tus canjes y su entrega quedarán aquí." />
          }
        >
          {(items) => (
            <ul className="divide-y rounded-lg border bg-card">
              {items.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 py-4">
                  <div>
                    <p className="font-semibold">{item.reward.name}</p>
                    <p className="text-sm text-muted-foreground">
                      {format.date(item.created_at)}, {plural(item.cost, "moneda", "monedas")}
                    </p>
                  </div>
                  <RedemptionStatus status={item.status} />
                </li>
              ))}
            </ul>
          )}
        </QueryView>
      </section>

      {chosen && coins !== undefined && (
        <ConfirmDialog
          title={`¿Canjear ${chosen.name}?`}
          description={
            <dl className="space-y-1 pt-1 tabular-nums">
              <Line label="Tienes" value={coins} />
              <Line label="Cuesta" value={chosen.cost} />
              <Line label="Te quedan" value={coins - chosen.cost} strong />
            </dl>
          }
          confirmLabel="Canjear"
          success="Canje enviado. Tu líder se encarga de la entrega."
          action={() => api.game.redeem(chosen.id)}
          onClose={() => setChosen(null)}
        />
      )}
    </div>
  );
}

function Line({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return (
    <div className={`flex justify-between ${strong ? "border-t pt-1 font-semibold text-foreground" : ""}`}>
      <dt>{label}</dt>
      <dd>{plural(value, "moneda", "monedas")}</dd>
    </div>
  );
}

function RewardCard({ reward, coins, onRedeem }: { reward: Reward; coins: number | undefined; onRedeem: () => void }) {
  const soldOut = reward.stock === 0;
  const missing = coins === undefined ? 0 : reward.cost - coins;
  return (
    <li className="flex flex-col rounded-lg border bg-card p-5">
      <div className="flex items-start justify-between gap-3">
        <span className="grid size-12 place-items-center rounded-md bg-mango text-foreground [&_svg]:size-6">
          <Icon name={reward.icon} />
        </span>
        <Points value={reward.cost} kind="coins" size="md" />
      </div>
      <h2 className="mt-4 font-display text-xl font-semibold leading-tight">{reward.name}</h2>
      <p className="mb-4 mt-1 text-sm text-muted-foreground">{reward.description}</p>
      <div className="mt-auto space-y-2">
        {reward.stock !== null && reward.stock > 0 && (
          <p className="text-sm text-muted-foreground">
            {reward.stock === 1 ? "Queda 1" : `Quedan ${reward.stock}`}
          </p>
        )}
        <Button className="w-full" disabled={coins === undefined || soldOut || missing > 0} onClick={onRedeem}>
          {soldOut ? "Agotado" : missing > 0 ? `Te faltan ${plural(missing, "moneda", "monedas")}` : "Canjear"}
        </Button>
      </div>
    </li>
  );
}
