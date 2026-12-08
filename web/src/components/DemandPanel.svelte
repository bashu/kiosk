<script lang="ts">
  import { untrack } from "svelte";

  import { api, type DemandHistory } from "../lib/api";
  import { formatCoefficient, PRODUCT_ICONS } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import Status from "./Status.svelte";

  let selected = $state<{ storeId: number; productCode: string } | null>(null);
  let history = $state<DemandHistory | null>(null);
  let historyError = $state<string | null>(null);

  const game = $derived(gameStore.game);
  const isBusy = $derived(gameStore.busyLabel !== null);

  async function loadHistory(storeId: number, productCode: string): Promise<void> {
    selected = { storeId, productCode };
    history = null;
    historyError = null;

    try {
      history = await api.readDemandHistory(storeId, productCode);
    } catch (error) {
      historyError = error instanceof Error ? error.message : String(error);
    }
  }

  async function reset(): Promise<void> {
    if (!confirm("Вернуть все коэффициенты спроса к 1,00? Проведённые операции не изменятся.")) {
      return;
    }

    const result = await gameStore.run("Сбрасываем адаптацию…", () => api.resetDemand());

    if (result) {
      gameStore.applyResult(result);

      if (selected) {
        await loadHistory(selected.storeId, selected.productCode);
      }
    }
  }

  // Reload the open history after every command; untracked, because loading writes `selected` itself.
  $effect(() => {
    void gameStore.revision;

    untrack(() => {
      if (selected) {
        loadHistory(selected.storeId, selected.productCode);
      }
    });
  });
</script>

{#if game}
  <section class="stack" aria-label="Адаптация спроса">
    <p class="hint">
      Коэффициент спроса каждого товара в каждой точке начинается с 1,00 и пересчитывается при закрытии дня по доле
      обслуженных покупателей этого товара. Если обслужено больше 90 %, спрос растёт, если меньше — падает. Шаг за день
      не больше 0,05, пределы — от 0,50 до 2,00. Коэффициент меняет, как часто выбирают товар и сколько покупателей
      приходит в точку. Прошлые операции он не меняет.
    </p>
    <div class="row">
      <button type="button" class="danger" onclick={reset} disabled={isBusy || gameStore.isOver}>Сбросить адаптацию</button>
    </div>

    {#each game.stores as store (store.id)}
      <div class="stack">
        <h3>{store.name}</h3>
        <ul class="coefficients">
          {#each store.items as item (item.product_code)}
            {@const deviation = item.demand_coefficient - 1}
            <li>
              <button
                type="button"
                class="coefficient"
                class:active={selected?.storeId === store.id && selected?.productCode === item.product_code}
                onclick={() => loadHistory(store.id, item.product_code)}
              >
                <span>{PRODUCT_ICONS[item.product_code] ?? ""} {item.name}</span>
                <span class="number" class:positive={deviation > 0.001} class:negative={deviation < -0.001}>
                  {formatCoefficient(item.demand_coefficient)}
                </span>
                <span class="scale" aria-hidden="true">
                  <span
                    class="fill"
                    class:up={deviation >= 0}
                    style:left="{deviation >= 0 ? 50 : 50 + deviation * 100}%"
                    style:width="{Math.abs(deviation) * 50}%"
                  ></span>
                </span>
              </button>
            </li>
          {/each}
        </ul>
      </div>
    {/each}

    {#if selected}
      <div class="card stack">
        <h3>
          {gameStore.productName(selected.productCode)} · {gameStore.storeName(selected.storeId)}
        </h3>
        {#if historyError}
          <Status kind="error" text={historyError} onRetry={() => selected && loadHistory(selected.storeId, selected.productCode)} />
        {:else if !history}
          <Status kind="loading" text="Загружаем историю спроса…" />
        {:else}
          <p>
            Сейчас <strong>{formatCoefficient(history.coefficient)}</strong>, начальное значение
            {formatCoefficient(history.initial)}.
          </p>
          {#if history.changes.length === 0}
            <Status kind="empty" text="Изменений ещё не было: у товара не было покупателей." />
          {:else}
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>День</th>
                    <th class="number">Было</th>
                    <th class="number">Стало</th>
                    <th class="number">Продано</th>
                    <th class="number">Упущено</th>
                    <th class="number">Обслужено</th>
                  </tr>
                </thead>
                <tbody>
                  {#each history.changes as change, index (index)}
                    <tr>
                      <td>{change.day}{#if change.reason === "reset"} <span class="badge">сброс</span>{/if}</td>
                      <td class="number">{formatCoefficient(change.old_value)}</td>
                      <td class="number">{formatCoefficient(change.new_value)}</td>
                      <td class="number">{change.reason === "reset" ? "—" : change.sold}</td>
                      <td class="number">{change.reason === "reset" ? "—" : change.lost}</td>
                      <td class="number">
                        {change.reason === "reset" || change.sold + change.lost === 0
                          ? "—"
                          : `${Math.round((change.sold / (change.sold + change.lost)) * 100)} %`}
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {/if}
        {/if}
      </div>
    {/if}
  </section>
{/if}

<style>
  .coefficients {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
    gap: 0.4rem;
  }

  .coefficient {
    width: 100%;
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 0.2rem 0.5rem;
    text-align: left;
    font-size: 0.88rem;
  }

  .coefficient.active {
    border-color: var(--color-accent);
    background: #fff4ea;
  }

  .scale {
    grid-column: 1 / -1;
    position: relative;
    height: 6px;
    background: linear-gradient(90deg, transparent calc(50% - 1px), var(--color-border) calc(50% - 1px) calc(50% + 1px), transparent calc(50% + 1px)),
      var(--color-surface-muted);
    border-radius: 3px;
    overflow: hidden;
  }

  .fill {
    position: absolute;
    top: 0;
    bottom: 0;
    background: var(--color-negative);
  }

  .fill.up {
    background: var(--color-positive);
  }

  p {
    margin: 0;
  }
</style>
