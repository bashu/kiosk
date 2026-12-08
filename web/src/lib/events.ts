import type { GameEvent } from "./api";
import { formatCoefficient, formatMoney, PRODUCT_ICONS } from "./format";

type Details = Record<string, unknown>;

function money(details: Details, key: string): string {
  return formatMoney(Number(details[key] ?? 0));
}

/** One-line description of an event for the feed. */
export function describeEvent(event: GameEvent, productName: (code: string) => string): string {
  const details = event.details as Details;
  const product = event.product_code ? `${PRODUCT_ICONS[event.product_code] ?? ""} ${productName(event.product_code)}` : "";

  switch (event.kind) {
    case "sale":
      return `Продано: ${product} на ${money(details, "amount")}`;
    case "lost_sale":
      return `Покупатель ушёл: нужно ${product} ×${details.quantity}, на складе ${details.available}`;
    case "delivery":
      return `Поставка на ${money(details, "amount")}`;
    case "refused":
      return String(details.message ?? "Отказ");
    case "expense":
      return `${details.title}: ${money(details, "amount")}`;
    case "withdrawal":
      return `Владелец забрал ${money(details, "amount")}`;
    case "rule_fired":
      return `Правило #${event.rule_id}: заказано ${product} ×${details.quantity} на ${money(details, "amount")}, остаток ${details.stock_before} → ${details.stock_after}${details.cut_to_capacity ? " (урезано до вместимости)" : ""}`;
    case "rule_refused":
      return `Правило #${event.rule_id} не выполнено: ${details.message}`;
    case "demand_changed": {
      const changes = (details.changes as { product_code: string; old: number; new: number }[]) ?? [];
      const moved = changes.filter((change) => change.old !== change.new);

      return `Спрос пересчитан у ${changes.length} товаров${moved.length ? `: ${moved
        .slice(0, 3)
        .map((change) => `${productName(change.product_code)} ${formatCoefficient(change.old)} → ${formatCoefficient(change.new)}`)
        .join(", ")}${moved.length > 3 ? "…" : ""}` : ""}`;
    }
    case "demand_reset":
      return `Адаптация сброшена: изменено коэффициентов ${details.changed}`;
    case "stage_changed":
      return `Новый этап: «${details.title}»`;
    case "store_opened":
      return `Открыта точка «${details.name}»`;
    case "shop_opened": {
      const customers = Object.values((details.customers as Record<string, number>) ?? {}).reduce((total, count) => total + count, 0);

      return `Магазин открыт: ожидается покупателей ${customers}`;
    }
    case "day_closed":
      return `День закрыт: выручка ${money(details, "revenue")}, прибыль ${money(details, "profit")}, продаж ${details.sales}, упущено ${details.lost_sales}`;
    case "bankruptcy":
      return `Банкротство: долг ${money(details, "debt")}`;
    default:
      return event.kind;
  }
}

export function getEventTone(event: GameEvent): "positive" | "negative" | "neutral" {
  if (["lost_sale", "refused", "rule_refused", "bankruptcy"].includes(event.kind)) {
    return "negative";
  }

  if (["sale", "stage_changed", "store_opened", "rule_fired"].includes(event.kind)) {
    return "positive";
  }

  return "neutral";
}
