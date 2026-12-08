import type { components } from "./api-types";

type Schemas = components["schemas"];

export type Game = Schemas["GameView"];
export type Store = Schemas["StoreView"];
export type Item = Schemas["ItemView"];
export type Product = Schemas["ProductView"];
export type Rule = Schemas["RuleView"];
export type GameEvent = Schemas["EventView"];
export type CommandResult = Schemas["CommandResult"];
export type LiveView = Schemas["LiveView"];
export type DayResult = Schemas["DayResult"];
export type DaySummary = Schemas["DaySummaryView"];
export type RunResult = Schemas["RunResult"];
export type OperationPage = Schemas["OperationPage"];
export type Operation = Schemas["OperationView"];
export type EventPage = Schemas["EventPage"];
export type PeriodReport = Schemas["PeriodReportView"];
export type Reconciliation = Schemas["ReconciliationView"];
export type DemandHistory = Schemas["DemandHistoryView"];
export type OperationKind = Schemas["OperationKind"];
export type EventKind = Schemas["EventKind"];
export type Source = Schemas["Source"];

type ErrorEnvelope = Schemas["ErrorResponse"];

/** A refusal or failure explained in the player's terms. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

type QueryValue = string | number | boolean | null | undefined | readonly (string | number)[];

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const params = new URLSearchParams();

  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === null || value === undefined || value === "") {
      continue;
    }

    if (Array.isArray(value)) {
      value.forEach((entry) => params.append(key, String(entry)));
    } else {
      params.append(key, String(value));
    }
  }

  const search = params.toString();

  return search ? `${path}?${search}` : path;
}

async function request<ResultType>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  options: { body?: unknown; query?: Record<string, QueryValue> } = {},
): Promise<ResultType> {
  let response: Response;

  try {
    response = await fetch(buildUrl(path, options.query), {
      method,
      headers: options.body === undefined ? {} : { "Content-Type": "application/json" },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError("Сервер недоступен. Проверьте, что он запущен, и повторите.", "network", 0);
  }

  if (response.status === 204) {
    return undefined as ResultType;
  }

  const payload: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    const envelope = payload as ErrorEnvelope | null;
    const message = envelope?.error?.message ?? `Ошибка сервера (${response.status}).`;

    throw new ApiError(message, envelope?.error?.code ?? "http_error", response.status);
  }

  return payload as ResultType;
}

export interface OperationQuery {
  kind?: OperationKind | "";
  store_id?: number | null;
  product_code?: string;
  source?: Source | "";
  rule_id?: number | null;
  operation_id?: number | null;
  day_from?: number | null;
  day_to?: number | null;
  page?: number;
  page_size?: number;
}

export interface EventQuery {
  kinds?: EventKind[];
  store_id?: number | null;
  rule_id?: number | null;
  day_from?: number | null;
  day_to?: number | null;
  page?: number;
  page_size?: number;
}

export const api = {
  readGame: () => request<Game>("GET", "/api/game"),
  readCatalog: () => request<Product[]>("GET", "/api/game/catalog"),
  startGame: (seed: number | null) => request<Game>("POST", "/api/game", { body: { seed } }),
  startDemo: () => request<Game>("POST", "/api/game/demo"),
  openShop: () => request<CommandResult>("POST", "/api/day/open"),
  closeDay: () => request<DayResult>("POST", "/api/day/close"),
  setSpeed: (speed: number) => request<CommandResult>("PUT", "/api/day/speed", { body: { speed } }),
  readLive: (afterEventId: number) => request<LiveView>("GET", "/api/day/live", { query: { after_event_id: afterEventId } }),
  runDays: (days: number) => request<RunResult>("POST", "/api/day/run", { body: { days } }),
  deliver: (storeId: number, lines: ({ product_code: string; quantity: number } | { product_code: string; fill: true })[]) =>
    request<CommandResult>("POST", `/api/stores/${storeId}/deliveries`, { body: { lines } }),
  setPrice: (storeId: number, productCode: string, price: number) =>
    request<CommandResult>("PUT", `/api/stores/${storeId}/prices/${encodeURIComponent(productCode)}`, { body: { price } }),
  openStore: (name: string) => request<CommandResult>("POST", "/api/stores", { body: { name } }),
  advanceStage: () => request<CommandResult>("POST", "/api/growth/advance"),
  withdraw: (amount: number) => request<CommandResult>("POST", "/api/owner/withdrawals", { body: { amount } }),
  listItems: (storeId: number | null, search: string) =>
    request<Item[]>("GET", "/api/items", { query: { store_id: storeId, search } }),
  listOperations: (query: OperationQuery) =>
    request<OperationPage>("GET", "/api/operations", { query: query as Record<string, QueryValue> }),
  listEvents: (query: EventQuery) => request<EventPage>("GET", "/api/events", { query: query as Record<string, QueryValue> }),
  readReport: (dayFrom: number, dayTo: number, storeId: number | null) =>
    request<PeriodReport>("GET", "/api/reports/period", { query: { day_from: dayFrom, day_to: dayTo, store_id: storeId } }),
  readReconciliation: () => request<Reconciliation>("GET", "/api/reports/reconciliation"),
  createRule: (rule: { store_id: number; product_code: string; threshold: number; target_level: number }) =>
    request<Rule>("POST", "/api/rules", { body: rule }),
  updateRule: (ruleId: number, rule: { threshold: number; target_level: number; enabled: boolean }) =>
    request<Rule>("PUT", `/api/rules/${ruleId}`, { body: rule }),
  deleteRule: (ruleId: number) => request<void>("DELETE", `/api/rules/${ruleId}`),
  readDemandHistory: (storeId: number, productCode: string) =>
    request<DemandHistory>("GET", `/api/demand/${storeId}/${encodeURIComponent(productCode)}`),
  resetDemand: () => request<CommandResult>("POST", "/api/demand/reset"),
};
