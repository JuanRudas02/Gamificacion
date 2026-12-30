import { Icon, Points } from "@/components/racha";
import type { FeedItem } from "@/lib/api";
import { useFormat } from "@/lib/format";

const KIND_ICON: Record<FeedItem["kind"], string> = {
  rule: "zap",
  challenge: "target",
  badge: "star",
  adjustment: "flag",
};

export function FeedList({ items }: { items: FeedItem[] }) {
  const format = useFormat();
  return (
    <ul className="divide-y">
      {items.map((item) => (
        <li key={item.id} className="flex items-start gap-3 py-3">
          <span className="mt-0.5 text-muted-foreground">
            <Icon className="size-5" name={item.event_type === "deal.won" ? "handshake" : KIND_ICON[item.kind]} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm">
              <span className="font-semibold">{item.player.name}</span>{" "}
              <span className="text-muted-foreground">{item.reason}</span>
            </p>
            <p className="break-words text-xs text-muted-foreground">
              {[item.title, item.amount ? format.money(item.amount) : null, format.relative(item.occurred_at)]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {item.xp !== 0 && <Points value={item.xp} size="sm" signed />}
        </li>
      ))}
    </ul>
  );
}
