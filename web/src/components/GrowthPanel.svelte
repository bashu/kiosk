<script lang="ts">
  import { api } from "../lib/api";
  import { formatMoney } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";

  let storeName = $state("");

  const game = $derived(gameStore.game);
  const growth = $derived(game?.growth);
  const isBusy = $derived(gameStore.busyLabel !== null);

  async function advance(): Promise<void> {
    const result = await gameStore.run("Переходим на новый этап…", () => api.advanceStage());

    if (result) {
      gameStore.applyResult(result);
    }
  }

  async function openStore(): Promise<void> {
    const name = storeName.trim();
    const result = await gameStore.run("Открываем точку…", () => api.openStore(name));

    if (result) {
      gameStore.applyResult(result);
      gameStore.selectedStoreId = result.game.stores.at(-1)?.id ?? gameStore.selectedStoreId;
      storeName = "";
    }
  }
</script>

{#if game && growth}
  <section class="stack" aria-label="Развитие">
    <ol class="stages">
      {#each [["kiosk", "Ларёк"], ["shop", "Магазин"], ["chain", "Сеть"]] as [code, title] (code)}
        <li class:current={growth.stage === code}>{title}</li>
      {/each}
    </ol>

    {#if growth.next_stage}
      <div class="card stack">
        <h3>Следующий этап: «{growth.next_stage_title}»</h3>
        <ul class="conditions">
          {#each growth.conditions as condition (condition.title)}
            {@const share = Math.min(100, (condition.current / condition.required) * 100)}
            <li>
              <div class="row between">
                <span>{condition.is_met ? "✅" : "⏳"} {condition.title}</span>
                <span class="number">
                  {condition.is_money ? formatMoney(condition.current) : condition.current} из
                  {condition.is_money ? formatMoney(condition.required) : condition.required}
                </span>
              </div>
              <span class="progress" aria-hidden="true"><span style:width="{share}%" class:met={condition.is_met}></span></span>
            </li>
          {/each}
        </ul>
        <p>Вложение в переход: <strong class="number">{formatMoney(growth.cost)}</strong></p>
        <div>
          <span class="hint">Что откроется:</span>
          <ul class="unlocks">
            {#each growth.unlocks as unlock (unlock)}
              <li>{unlock}</li>
            {/each}
          </ul>
        </div>
        <button
          type="button"
          class="primary"
          onclick={advance}
          disabled={isBusy || !growth.can_advance || gameStore.isOver}
          title={growth.can_advance ? "" : "Сначала выполните все условия"}
        >
          Перейти на этап «{growth.next_stage_title}»
        </button>
      </div>
    {:else}
      <p>Бизнес на последнем этапе — «Сеть».</p>
    {/if}

    {#if growth.stage === "chain"}
      <div class="card stack">
        <h3>Новая точка · {growth.store_count} из {growth.max_stores}</h3>
        <p class="hint">
          Открытие стоит {formatMoney(growth.store_opening_cost)}. У новой точки пустой склад, рыночные цены и спрос ×1,00;
          деньги общие для всей сети.
        </p>
        <form class="row" onsubmit={(event) => { event.preventDefault(); openStore(); }}>
          <input type="text" placeholder="Название точки" maxlength="40" bind:value={storeName} required />
          <button
            type="submit"
            disabled={isBusy || !storeName.trim() || growth.store_count >= growth.max_stores || gameStore.isOver}
          >
            Открыть точку
          </button>
        </form>
      </div>
    {/if}
  </section>
{/if}

<style>
  .stages {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    gap: 0.4rem;
  }

  .stages li {
    flex: 1;
    text-align: center;
    padding: 0.4rem;
    border-radius: 8px;
    background: var(--color-surface-muted);
    color: var(--color-text-muted);
  }

  .stages li.current {
    background: var(--color-accent);
    color: #fff;
    font-weight: 600;
  }

  .conditions,
  .unlocks {
    margin: 0;
    padding-left: 1.1rem;
    display: grid;
    gap: 0.4rem;
  }

  .conditions {
    list-style: none;
    padding: 0;
  }

  .between {
    justify-content: space-between;
  }

  .progress {
    display: block;
    height: 6px;
    background: var(--color-surface-muted);
    border-radius: 3px;
    overflow: hidden;
  }

  .progress span {
    display: block;
    height: 100%;
    background: var(--color-warning);
  }

  .progress span.met {
    background: var(--color-positive);
  }

  p {
    margin: 0;
  }
</style>
