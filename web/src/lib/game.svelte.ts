import {
  ApiError,
  api,
  type CommandResult,
  type DaySummary,
  type Game,
  type GameEvent,
  type LiveView,
  type Product,
  type RunResult,
} from "./api";

export type Notice = { kind: "error" | "info"; text: string };

/** A customer the scene has to show; `key` is unique across updates. */
export type SceneVisit = { key: number; event: GameEvent };

const OPEN_POLL_MS = 500;
const CLOSED_POLL_MS = 2000;
const TABLE_REFRESH_MS = 3000;
const SCENE_VISITS_PER_STORE = 4;

/** Keep only the newest visits of every store, in their order. */
function keepLatestPerStore(visits: SceneVisit[], limit: number): SceneVisit[] {
  const seen = new Map<number | null | undefined, number>();
  const kept: SceneVisit[] = [];

  for (const visit of [...visits].reverse()) {
    const count = seen.get(visit.event.store_id) ?? 0;

    if (count < limit) {
      kept.push(visit);
      seen.set(visit.event.store_id, count + 1);
    }
  }

  return kept.reverse();
}

/** Shared game state: the last known game, what is running now, and what the last updates produced. */
class GameStore {
  game = $state<Game | null>(null);
  catalog = $state<Product[]>([]);
  selectedStoreId = $state(1);
  hasNoGame = $state(false);
  isLoading = $state(true);
  isOffline = $state(false);
  loadError = $state<string | null>(null);
  busyLabel = $state<string | null>(null);
  notice = $state<Notice | null>(null);
  sceneVisits = $state<SceneVisit[]>([]);
  hiddenVisits = $state(0);
  lastSummary = $state<DaySummary | null>(null);
  lastRun = $state<RunResult | null>(null);
  /** Grows when tables and panels should reload; at most every few seconds while the day runs. */
  revision = $state(0);

  private cursor = 0;
  private visitKey = 0;
  private pollTimer: ReturnType<typeof setTimeout> | null = null;
  private lastRefreshAt = 0;
  private hasNews = false;

  get isOver(): boolean {
    return this.game?.over_day !== null && this.game?.over_day !== undefined;
  }

  get isOpen(): boolean {
    return this.game?.phase === "open";
  }

  get selectedStore() {
    return this.game?.stores.find((store) => store.id === this.selectedStoreId) ?? this.game?.stores[0] ?? null;
  }

  productName(code: string): string {
    return this.catalog.find((product) => product.code === code)?.name ?? code;
  }

  storeName(storeId: number | null | undefined): string {
    if (storeId === null || storeId === undefined) {
      return "Компания";
    }

    return this.game?.stores.find((store) => store.id === storeId)?.name ?? `Точка #${storeId}`;
  }

  /** Load the game and the catalog, then follow the clock; a missing game is a normal state, not an error. */
  async load(): Promise<void> {
    this.isLoading = true;
    this.loadError = null;

    try {
      this.catalog = await api.readCatalog();
      this.applyLive(await api.readLive(0));
      this.hasNoGame = false;
      this.schedulePoll();
    } catch (error) {
      if (error instanceof ApiError && error.code === "no_game") {
        this.hasNoGame = true;
      } else {
        this.loadError = error instanceof Error ? error.message : String(error);
      }
    } finally {
      this.isLoading = false;
    }
  }

  /** Run a command, keep the previous data on failure and show the reason. Returns the result or null. */
  async run<ResultType>(label: string, command: () => Promise<ResultType>): Promise<ResultType | null> {
    if (this.busyLabel) {
      return null;
    }

    this.busyLabel = label;
    this.notice = null;

    try {
      const result = await command();
      this.revision += 1;

      return result;
    } catch (error) {
      this.notice = { kind: "error", text: error instanceof Error ? error.message : String(error) };

      // A refusal may still change what the server shows, for example a recorded refusal or the end of the game.
      if (error instanceof ApiError && error.status === 409) {
        await this.refresh();
      }

      return null;
    } finally {
      this.busyLabel = null;
    }
  }

  /** Apply a command result: the new state; customers and closed days come with the next update. */
  applyResult(result: CommandResult): void {
    this.game = result.game;
    this.schedulePoll(0);
  }

  async refresh(): Promise<void> {
    try {
      this.game = await api.readGame();
    } catch {
      // The notice of the failed command is already shown; the previous state stays on screen.
    }
  }

  startNewGame(game: Game): void {
    this.game = game;
    this.hasNoGame = false;
    this.selectedStoreId = game.stores[0]?.id ?? 1;
    this.cursor = 0;
    this.sceneVisits = [];
    this.hiddenVisits = 0;
    this.lastSummary = null;
    this.lastRun = null;
    this.revision += 1;
    this.schedulePoll(0);
  }

  forgetVisit(key: number): void {
    this.sceneVisits = this.sceneVisits.filter((visit) => visit.key !== key);
  }

  /** Ask the server what happened since the last update: every 0.5 s while the shop is open, every 2 s otherwise. */
  private schedulePoll(delayMs?: number): void {
    if (this.pollTimer !== null) {
      clearTimeout(this.pollTimer);
    }

    const delay = delayMs ?? (this.isOpen ? OPEN_POLL_MS : CLOSED_POLL_MS);
    this.pollTimer = setTimeout(() => this.poll(), delay);
  }

  private async poll(): Promise<void> {
    // A hidden page does not ask, so the server pauses the day; commands in progress update the state themselves.
    if (document.hidden || this.busyLabel || this.hasNoGame) {
      this.schedulePoll();

      return;
    }

    try {
      this.applyLive(await api.readLive(this.cursor));
      this.isOffline = false;
    } catch (error) {
      const isNoGame = error instanceof ApiError && error.code === "no_game";
      this.isOffline = !isNoGame;
      this.hasNoGame ||= isNoGame;
    }

    this.schedulePoll();
  }

  private applyLive(live: LiveView): void {
    // Customers and summaries are shown only for a day the page watched; a run or a close reports its own result.
    const wasOpen = this.isOpen;
    this.game = live.game;

    if (this.cursor > 0 && wasOpen) {
      const visits = live.visits.map((event) => ({ key: ++this.visitKey, event }));
      this.sceneVisits = keepLatestPerStore([...this.sceneVisits, ...visits], SCENE_VISITS_PER_STORE);
      // Visits in $state are proxies, so the new ones are found by key, not by identity.
      const newKeys = new Set(visits.map((visit) => visit.key));
      const shown = this.sceneVisits.filter((visit) => newKeys.has(visit.key)).length;
      this.hiddenVisits = live.visit_count - shown;

      if (live.closed_days.length > 0) {
        this.lastSummary = live.closed_days.at(-1) ?? null;
        this.lastRun = null;
        this.hasNews = true;
        this.lastRefreshAt = 0;
      }
    }

    this.hasNews ||= this.cursor > 0 && live.last_event_id > this.cursor;
    this.cursor = live.last_event_id;

    if (this.hasNews && Date.now() - this.lastRefreshAt >= TABLE_REFRESH_MS) {
      this.revision += 1;
      this.lastRefreshAt = Date.now();
      this.hasNews = false;
    }
  }
}

export const gameStore = new GameStore();
