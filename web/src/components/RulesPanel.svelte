<script lang="ts">
  import { api, type EventPage, type Rule } from "../lib/api";
  import { describeEvent } from "../lib/events";
  import { PRODUCT_ICONS } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import Status from "./Status.svelte";

  let newStoreId = $state<number>(gameStore.selectedStoreId);
  let newProductCode = $state("");
  let newThreshold = $state(10);
  let newTargetLevel = $state(40);
  let historyRuleId = $state<number | null>(null);
  let history = $state<EventPage | null>(null);
  let historyError = $state<string | null>(null);

  const game = $derived(gameStore.game);
  const isBusy = $derived(gameStore.busyLabel !== null);
  const storeItems = $derived(game?.stores.find((store) => store.id === newStoreId)?.items ?? []);

  async function create(): Promise<void> {
    const rule = await gameStore.run("Сохраняем правило…", () =>
      api.createRule({
        store_id: newStoreId,
        product_code: newProductCode,
        threshold: newThreshold,
        target_level: newTargetLevel,
      }),
    );

    if (rule) {
      await gameStore.refresh();
      newProductCode = "";
    }
  }

  async function update(rule: Rule, changes: Partial<Rule>): Promise<void> {
    await gameStore.run("Сохраняем правило…", () =>
      api.updateRule(rule.id, {
        threshold: changes.threshold ?? rule.threshold,
        target_level: changes.target_level ?? rule.target_level,
        enabled: changes.enabled ?? rule.enabled,
      }),
    );

    // Refresh in both cases: a refused change must put the saved values back into the inputs.
    await gameStore.refresh();
  }

  async function remove(rule: Rule): Promise<void> {
    if (!confirm(`Удалить правило #${rule.id}? История срабатываний останется в журнале.`)) {
      return;
    }

    await gameStore.run("Удаляем правило…", () => api.deleteRule(rule.id));
    await gameStore.refresh();
  }

  async function loadHistory(ruleId: number): Promise<void> {
    historyRuleId = ruleId;
    historyError = null;
    history = null;

    try {
      history = await api.listEvents({ rule_id: ruleId, page_size: 30 });
    } catch (error) {
      historyError = error instanceof Error ? error.message : String(error);
    }
  }
</script>

{#if game}
  <section class="stack" aria-label="Правила автозаказа">
    {#if !game.growth.automation}
      <Status kind="empty" text="Правила автозаказа открываются на этапе «Магазин». Условия перехода — во вкладке «Развитие»." />
    {:else}
      <p class="hint">
        Правило проверяется сразу после каждой продажи товара, при открытии магазина и при сохранении правила: если
        остаток не больше порога, товар заказывается до целевого уровня. Если денег не хватает или касса в долге, заказ
        не выполняется, а отказ записывается в журнал не чаще раза в день.
      </p>

      <form class="row create" onsubmit={(event) => { event.preventDefault(); create(); }}>
        <select bind:value={newStoreId} aria-label="Точка">
          {#each game.stores as store (store.id)}
            <option value={store.id}>{store.name}</option>
          {/each}
        </select>
        <select bind:value={newProductCode} aria-label="Товар" required>
          <option value="" disabled>товар</option>
          {#each storeItems as item (item.product_code)}
            <option value={item.product_code}>{item.name}</option>
          {/each}
        </select>
        <label class="row">при остатке ≤ <input type="number" min="0" bind:value={newThreshold} class="short" /></label>
        <label class="row">заказать до <input type="number" min="1" bind:value={newTargetLevel} class="short" /></label>
        <button type="submit" class="primary" disabled={isBusy || !newProductCode || gameStore.isOver}>Добавить</button>
      </form>

      {#if game.rules.length === 0}
        <Status kind="empty" text="Правил пока нет." />
      {:else}
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Точка</th>
                <th>Товар</th>
                <th class="number">Порог</th>
                <th class="number">До уровня</th>
                <th>Вкл.</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {#each game.rules as rule (rule.id)}
                <tr>
                  <td>{rule.id}</td>
                  <td>{gameStore.storeName(rule.store_id)}</td>
                  <td>{PRODUCT_ICONS[rule.product_code] ?? ""} {gameStore.productName(rule.product_code)}</td>
                  <td class="number">
                    <input
                      type="number"
                      min="0"
                      class="short"
                      value={rule.threshold}
                      aria-label="Порог правила #{rule.id}"
                      onchange={(event) => update(rule, { threshold: Number(event.currentTarget.value) })}
                      disabled={isBusy || gameStore.isOver}
                    />
                  </td>
                  <td class="number">
                    <input
                      type="number"
                      min="1"
                      class="short"
                      value={rule.target_level}
                      aria-label="Целевой уровень правила #{rule.id}"
                      onchange={(event) => update(rule, { target_level: Number(event.currentTarget.value) })}
                      disabled={isBusy || gameStore.isOver}
                    />
                  </td>
                  <td>
                    <input
                      type="checkbox"
                      checked={rule.enabled}
                      aria-label="Правило #{rule.id} включено"
                      onchange={(event) => update(rule, { enabled: event.currentTarget.checked })}
                      disabled={isBusy || gameStore.isOver}
                    />
                  </td>
                  <td class="row">
                    <button type="button" onclick={() => loadHistory(rule.id)}>История</button>
                    <button type="button" class="danger" onclick={() => remove(rule)} disabled={isBusy || gameStore.isOver}>
                      Удалить
                    </button>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}

      {#if historyRuleId !== null}
        <div class="card stack">
          <h3>История правила #{historyRuleId}</h3>
          {#if historyError}
            <Status kind="error" text={historyError} onRetry={() => loadHistory(historyRuleId!)} />
          {:else if !history}
            <Status kind="loading" text="Загружаем историю…" />
          {:else if history.rows.length === 0}
            <Status kind="empty" text="Правило ещё не срабатывало." />
          {:else}
            <ul class="history">
              {#each history.rows as event (event.id)}
                <li class:negative={event.kind === "rule_refused"}>
                  <span class="number">день {event.day}</span> · {describeEvent(event, (code) => gameStore.productName(code))}
                </li>
              {/each}
            </ul>
          {/if}
        </div>
      {/if}
    {/if}
  </section>
{/if}

<style>
  .short {
    width: 4.5rem;
  }

  .history {
    margin: 0;
    padding-left: 1.1rem;
    display: grid;
    gap: 0.25rem;
    font-size: 0.9rem;
  }
</style>
