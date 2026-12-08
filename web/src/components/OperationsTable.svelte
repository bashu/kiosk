<script lang="ts">
  import { api, type OperationKind, type OperationPage, type OperationQuery, type Source } from "../lib/api";
  import { formatMoney, formatMoneyDelta, OPERATION_KIND_TITLES, PRODUCT_ICONS, SOURCE_TITLES } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import Status from "./Status.svelte";

  interface Props {
    focusOperationId?: number | null;
  }

  let { focusOperationId = $bindable(null) }: Props = $props();

  const PAGE_SIZE = 25;

  let kind = $state<OperationKind | "">("");
  let storeId = $state<number | null>(null);
  let productCode = $state("");
  let source = $state<Source | "">("");
  let ruleId = $state<number | null>(null);
  let dayFrom = $state<number | null>(null);
  let dayTo = $state<number | null>(null);
  let page = $state(1);
  let result = $state<OperationPage | null>(null);
  let error = $state<string | null>(null);
  let isLoading = $state(false);

  const query = $derived<OperationQuery>({
    kind,
    store_id: storeId,
    product_code: productCode,
    source,
    rule_id: ruleId,
    operation_id: focusOperationId,
    day_from: dayFrom,
    day_to: dayTo,
    page,
    page_size: PAGE_SIZE,
  });
  const pageCount = $derived(result ? Math.max(1, Math.ceil(result.total_count / PAGE_SIZE)) : 1);

  async function load(currentQuery: OperationQuery): Promise<void> {
    isLoading = true;
    error = null;

    try {
      result = await api.listOperations(currentQuery);
    } catch (loadError) {
      error = loadError instanceof Error ? loadError.message : String(loadError);
    } finally {
      isLoading = false;
    }
  }

  $effect(() => {
    void gameStore.revision;
    load(query);
  });

  function resetFilters(): void {
    kind = "";
    storeId = null;
    productCode = "";
    source = "";
    ruleId = null;
    dayFrom = null;
    dayTo = null;
    focusOperationId = null;
    page = 1;
  }

  function firstPage(): void {
    page = 1;
  }
</script>

<section class="stack" aria-label="Операции">
  <form class="filters" onsubmit={(event) => event.preventDefault()}>
    <label>
      <span class="hint">Тип</span>
      <select bind:value={kind} onchange={firstPage}>
        <option value="">все</option>
        {#each Object.entries(OPERATION_KIND_TITLES) as [value, title] (value)}
          <option {value}>{title}</option>
        {/each}
      </select>
    </label>
    <label>
      <span class="hint">Точка</span>
      <select bind:value={storeId} onchange={firstPage}>
        <option value={null}>все</option>
        {#each gameStore.game?.stores ?? [] as store (store.id)}
          <option value={store.id}>{store.name}</option>
        {/each}
      </select>
    </label>
    <label>
      <span class="hint">Товар</span>
      <select bind:value={productCode} onchange={firstPage}>
        <option value="">все</option>
        {#each gameStore.catalog as product (product.code)}
          <option value={product.code}>{product.name}</option>
        {/each}
      </select>
    </label>
    <label>
      <span class="hint">Источник</span>
      <select bind:value={source} onchange={firstPage}>
        <option value="">все</option>
        {#each Object.entries(SOURCE_TITLES) as [value, title] (value)}
          <option {value}>{title}</option>
        {/each}
      </select>
    </label>
    <label>
      <span class="hint">Правило #</span>
      <input type="number" min="1" bind:value={ruleId} oninput={firstPage} class="short" />
    </label>
    <label>
      <span class="hint">Дни с</span>
      <input type="number" min="1" bind:value={dayFrom} oninput={firstPage} class="short" />
    </label>
    <label>
      <span class="hint">по</span>
      <input type="number" min="1" bind:value={dayTo} oninput={firstPage} class="short" />
    </label>
    <button type="button" onclick={resetFilters}>Сбросить</button>
  </form>

  {#if focusOperationId}
    <p class="hint">Показана операция #{focusOperationId} из ленты событий.</p>
  {/if}

  {#if error}
    <Status kind="error" text={error} onRetry={() => load(query)} />
  {:else if !result}
    <Status kind="loading" text="Загружаем операции…" />
  {:else if result.rows.length === 0}
    <Status kind="empty" text="Под фильтры не попала ни одна операция." />
  {:else}
    <div class="totals">
      <span>Найдено: <strong class="number">{result.totals.count}</strong></span>
      <span>Деньги компании: <strong class="number">{formatMoneyDelta(result.totals.cash_delta)}</strong></span>
      {#if result.totals.owner_delta}
        <span>Владельцу: <strong class="number">{formatMoney(result.totals.owner_delta)}</strong></span>
      {/if}
      {#if productCode}
        <span>Количество: <strong class="number">{result.totals.quantity_delta > 0 ? "+" : ""}{result.totals.quantity_delta}</strong></span>
      {/if}
      <span class="hint">итоги по всей выборке, не только по странице</span>
    </div>
    <div class="table-wrap" class:dim={isLoading}>
      <table>
        <thead>
          <tr>
            <th class="number">#</th>
            <th>День</th>
            <th>Тип</th>
            <th>Точка</th>
            <th>Товары</th>
            <th class="number">Деньги</th>
            <th class="wide">Источник</th>
          </tr>
        </thead>
        <tbody>
          {#each result.rows as operation (operation.id)}
            <tr>
              <td class="number">{operation.id}</td>
              <td>{operation.day}</td>
              <td>{operation.title || OPERATION_KIND_TITLES[operation.kind as OperationKind]}</td>
              <td>{gameStore.storeName(operation.store_id)}</td>
              <td>
                {#each operation.lines as line (line.product_code)}
                  <div class="number line">
                    {PRODUCT_ICONS[line.product_code] ?? ""}
                    {gameStore.productName(line.product_code)}
                    {line.quantity_delta > 0 ? "+" : ""}{line.quantity_delta} × {formatMoney(line.unit_price)}
                  </div>
                {:else}
                  <span class="muted">—</span>
                {/each}
              </td>
              <td class="number" class:positive={operation.cash_delta > 0} class:negative={operation.cash_delta < 0}>
                {formatMoneyDelta(operation.cash_delta)}
              </td>
              <td class="wide">
                {SOURCE_TITLES[operation.source as Source] ?? operation.source}{#if operation.rule_id}&nbsp;#{operation.rule_id}{/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <div class="row">
      <button type="button" onclick={() => (page -= 1)} disabled={page <= 1}>←</button>
      <span class="hint">стр. {page} из {pageCount}</span>
      <button type="button" onclick={() => (page += 1)} disabled={page >= pageCount}>→</button>
    </div>
  {/if}
</section>

<style>
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: flex-end;
  }

  .filters label {
    display: grid;
    gap: 0.15rem;
  }

  .short {
    width: 5rem;
  }

  .totals {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 1rem;
    align-items: baseline;
    padding: 0.5rem 0.75rem;
    background: var(--color-surface-muted);
    border-radius: 8px;
  }

  .line {
    font-size: 0.85rem;
  }

  .dim {
    opacity: 0.6;
  }

  @media (max-width: 640px) {
    .wide {
      display: none;
    }
  }
</style>
