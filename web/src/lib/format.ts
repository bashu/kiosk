import type { EventKind, OperationKind, Source } from "./api";

const moneyFormatter = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Format kopecks as rubles, for example "1 234,50 ₽". */
export function formatMoney(kopecks: number): string {
  return `${moneyFormatter.format(kopecks / 100)} ₽`;
}

/** Format a signed money change, for example "+90,00 ₽" or "−300,00 ₽". */
export function formatMoneyDelta(kopecks: number): string {
  const sign = kopecks > 0 ? "+" : kopecks < 0 ? "−" : "";

  return `${sign}${formatMoney(Math.abs(kopecks))}`;
}

/** Parse a ruble amount typed by the player ("12,50", "1 000") into kopecks; null when it is not a number. */
export function parseRubles(text: string): number | null {
  const cleaned = text.replace(/[\s ₽]/g, "").replace(",", ".");

  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) {
    return null;
  }

  return Math.round(Number(cleaned) * 100);
}

/** Rubles for an input field, for example "90,00". */
export function toRublesInput(kopecks: number): string {
  return (kopecks / 100).toFixed(2).replace(".", ",");
}

export function formatCoefficient(value: number): string {
  return `×${value.toFixed(2).replace(".", ",")}`;
}

export const PRODUCT_ICONS: Record<string, string> = {
  water: "💧",
  bread: "🍞",
  milk: "🥛",
  chips: "🍟",
  chocolate: "🍫",
  eggs: "🥚",
  pasta: "🍝",
  apples: "🍎",
  juice: "🧃",
  cookies: "🍪",
  cheese: "🧀",
  coffee: "☕",
};

export const OPERATION_KIND_TITLES: Record<OperationKind, string> = {
  delivery: "Поставка",
  sale: "Продажа",
  expense: "Расход",
  investment: "Вложение",
  withdrawal: "Изъятие",
};

export const SOURCE_TITLES: Record<Source, string> = {
  player: "Игрок",
  customer: "Покупатель",
  rule: "Правило",
  system: "Система",
};

export const EVENT_KIND_TITLES: Record<EventKind, string> = {
  sale: "Продажа",
  lost_sale: "Упущенная продажа",
  delivery: "Поставка",
  refused: "Отказ",
  expense: "Расход",
  withdrawal: "Изъятие",
  rule_fired: "Сработало правило",
  rule_refused: "Отказ правила",
  demand_changed: "Изменился спрос",
  demand_reset: "Сброс адаптации",
  stage_changed: "Новый этап",
  store_opened: "Открыта точка",
  shop_opened: "Магазин открыт",
  day_closed: "День закрыт",
  bankruptcy: "Банкротство",
};

export function pluralize(count: number, one: string, few: string, many: string): string {
  const lastTwo = Math.abs(count) % 100;
  const last = lastTwo % 10;

  if (lastTwo > 10 && lastTwo < 20) {
    return many;
  }

  if (last === 1) {
    return one;
  }

  if (last >= 2 && last <= 4) {
    return few;
  }

  return many;
}
