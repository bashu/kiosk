<script lang="ts">
  import { api } from "../lib/api";
  import { formatMoney, parseRubles, pluralize } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";

  let runDays = $state(30);
  let withdrawalText = $state("");

  const game = $derived(gameStore.game);
  const store = $derived(gameStore.selectedStore);
  const isBusy = $derived(gameStore.busyLabel !== null);
  const overReason = $derived(gameStore.isOver ? "Игра окончена: начните новую игру." : null);
  const withdrawalAmount = $derived(parseRubles(withdrawalText));
  const withdrawalReason = $derived(
    overReason ??
      (game?.is_in_debt
        ? "Касса в долге: изъятие невозможно."
        : withdrawalText && withdrawalAmount === null
          ? "Введите сумму в рублях, например 1000 или 250,50."
          : null),
  );

  const elapsedSeconds = $derived(game ? Math.floor(game.elapsed_ms / 1000) : 0);
  const daySeconds = $derived(game ? game.day_length_ms / 1000 : 60);
  const dayShare = $derived(game ? (game.elapsed_ms / game.day_length_ms) * 100 : 0);
  const arrived = $derived(game?.stores.reduce((total, candidate) => total + candidate.arrived_customers, 0) ?? 0);
  const expected = $derived(game?.stores.reduce((total, candidate) => total + candidate.expected_customers, 0) ?? 0);

  async function openShop(): Promise<void> {
    const result = await gameStore.run("Открываем магазин…", () => api.openShop());

    if (result) {
      gameStore.applyResult(result);
      gameStore.lastSummary = null;
      gameStore.lastRun = null;
    }
  }

  async function closeDay(): Promise<void> {
    const question = gameStore.isOpen
      ? "Закрыть магазин сейчас? Покупатели, которые ещё не пришли, сегодня не придут, а аренда спишется полностью."
      : "Пропустить день, не открывая магазин? Покупателей не будет, а аренда спишется.";

    if (!confirm(question)) {
      return;
    }

    const result = await gameStore.run("Закрываем день…", () => api.closeDay());

    if (result) {
      gameStore.applyResult(result);
      gameStore.lastSummary = result.summary;
      gameStore.lastRun = null;
    }
  }

  async function changeSpeed(speed: number): Promise<void> {
    const result = await gameStore.run(`Скорость ×${speed}…`, () => api.setSpeed(speed));

    if (result) {
      gameStore.applyResult(result);
    }
  }

  async function run(): Promise<void> {
    const days = Math.trunc(runDays);
    const result = await gameStore.run(`Идёт прогон ${days} ${pluralize(days, "дня", "дней", "дней")}…`, () =>
      api.runDays(days),
    );

    if (result) {
      gameStore.game = result.game;
      gameStore.lastRun = result;
      gameStore.lastSummary = null;
    }
  }

  async function withdraw(): Promise<void> {
    if (withdrawalAmount === null || withdrawalAmount <= 0) {
      return;
    }

    const result = await gameStore.run("Переводим владельцу…", () => api.withdraw(withdrawalAmount));

    if (result) {
      gameStore.applyResult(result);
      withdrawalText = "";
    }
  }
</script>

{#if game && store}
  <section class="card actions" aria-label="Действия">
    <div class="group">
      {#if gameStore.isOpen}
        <button
          type="button"
          onclick={closeDay}
          disabled={isBusy || overReason !== null}
          title="Оставшиеся покупатели не придут"
        >
          🔒 Закрыть досрочно
        </button>
      {:else}
        <button
          type="button"
          class="primary"
          onclick={openShop}
          disabled={isBusy || overReason !== null}
          title={overReason ?? "Начать день: покупатели будут приходить сами"}
        >
          🔓 Открыть магазин
        </button>
        <button
          type="button"
          onclick={closeDay}
          disabled={isBusy || overReason !== null}
          title={overReason ?? "Закрыть день без покупателей"}
        >
          Пропустить день
        </button>
      {/if}
    </div>

    <div class="group clock" aria-label="Время дня">
      <div class="field">
        <span class="hint">
          {#if gameStore.isOpen}
            День {game.day}: {elapsedSeconds} с из {daySeconds} · покупателей {arrived} из {expected}
          {:else}
            День {game.day}: магазин закрыт
          {/if}
        </span>
        <span class="bar" role="progressbar" aria-valuemin="0" aria-valuemax={daySeconds} aria-valuenow={elapsedSeconds}>
          <span style:width="{dayShare}%" class:running={gameStore.isOpen}></span>
        </span>
      </div>
      <div class="speeds" role="group" aria-label="Скорость">
        {#each game.speeds as speed (speed)}
          <button
            type="button"
            class:active={game.speed === speed}
            aria-pressed={game.speed === speed}
            onclick={() => changeSpeed(speed)}
            disabled={isBusy || overReason !== null || game.speed === speed}
          >
            ×{speed}
          </button>
        {/each}
      </div>
    </div>

    <div class="group">
      <label class="field">
        <span class="hint">Дней</span>
        <input type="number" min="1" max={game.max_run_days} bind:value={runDays} class="days" />
      </label>
      <button
        type="button"
        onclick={run}
        disabled={isBusy || overReason !== null || !(runDays >= 1 && runDays <= game.max_run_days)}
        title={overReason ?? `Сыграть сразу от 1 до ${game.max_run_days} дней, начиная с текущего`}
      >
        ⏩ Прогнать
      </button>
    </div>

    <div class="group">
      <label class="field">
        <span class="hint">Забрать себе, ₽</span>
        <input type="text" inputmode="decimal" placeholder="1000" bind:value={withdrawalText} class="amount" />
      </label>
      <button
        type="button"
        onclick={withdraw}
        disabled={isBusy || withdrawalReason !== null || !withdrawalAmount}
        title={withdrawalReason ?? `В кассе ${formatMoney(game.cash)}`}
      >
        💼 Забрать
      </button>
    </div>

    {#if overReason || withdrawalReason}
      <p class="hint reason">{overReason ?? withdrawalReason}</p>
    {/if}
  </section>
{/if}

<style>
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem 1.25rem;
    align-items: flex-end;
  }

  .group {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: flex-end;
  }

  .field {
    display: grid;
    gap: 0.15rem;
  }

  .days {
    width: 5rem;
  }

  .clock {
    flex: 1 1 260px;
  }

  .clock .field {
    flex: 1;
    min-width: 180px;
  }

  .bar {
    display: block;
    height: 8px;
    border-radius: 4px;
    background: var(--color-surface-muted);
    overflow: hidden;
  }

  .bar span {
    display: block;
    height: 100%;
    background: var(--color-border);
  }

  .bar span.running {
    background: var(--color-accent);
    transition: width 0.5s linear;
  }

  .speeds {
    display: flex;
  }

  .speeds button {
    border-radius: 0;
    padding: 0.4rem 0.6rem;
  }

  .speeds button:first-child {
    border-radius: 8px 0 0 8px;
  }

  .speeds button:last-child {
    border-radius: 0 8px 8px 0;
  }

  .speeds button.active {
    background: var(--color-text);
    border-color: var(--color-text);
    color: #fff;
    opacity: 1;
  }

  .amount {
    width: 7rem;
  }

  .reason {
    flex-basis: 100%;
    margin: 0;
  }

  @media (max-width: 640px) {
    .group {
      width: 100%;
    }

    .group button {
      flex: 1;
    }
  }
</style>
