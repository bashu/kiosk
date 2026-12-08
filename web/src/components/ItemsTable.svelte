<script lang="ts">
  import { api, type Item } from "../lib/api";
  import { formatCoefficient, formatMoney, PRODUCT_ICONS } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import Status from "./Status.svelte";

  let search = $state("");
  let storeId = $state<number | null>(null);
  let items = $state<Item[] | null>(null);
  let error = $state<string | null>(null);

  async function load(currentStoreId: number | null, currentSearch: string): Promise<void> {
    error = null;

    try {
      items = await api.listItems(currentStoreId, currentSearch);
    } catch (loadError) {
      error = loadError instanceof Error ? loadError.message : String(loadError);
    }
  }

  $effect(() => {
    void gameStore.revision;
    load(storeId, search);
  });
</script>

<section class="stack" aria-label="Товары">
  <div class="row">
    <label class="row">
      <span class="hint">Поиск</span>
      <input type="search" placeholder="например, молоко" bind:value={search} maxlength="64" />
    </label>
    <label class="row">
      <span class="hint">Точка</span>
      <select bind:value={storeId}>
        <option value={null}>все</option>
        {#each gameStore.game?.stores ?? [] as store (store.id)}
          <option value={store.id}>{store.name}</option>
        {/each}
      </select>
    </label>
  </div>

  {#if error}
    <Status kind="error" text={error} onRetry={() => load(storeId, search)} />
  {:else if !items}
    <Status kind="loading" text="Загружаем товары…" />
  {:else if items.length === 0}
    <Status kind="empty" text="Ничего не найдено." />
  {:else}
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Точка</th>
            <th>Товар</th>
            <th class="number">Остаток</th>
            <th class="number">Закупка</th>
            <th class="number">Рынок</th>
            <th class="number">Цена</th>
            <th class="number">Спрос</th>
          </tr>
        </thead>
        <tbody>
          {#each items as item (`${item.store_id}-${item.product_code}`)}
            <tr>
              <td>{gameStore.storeName(item.store_id)}</td>
              <td>{PRODUCT_ICONS[item.product_code] ?? ""} {item.name}</td>
              <td class="number" class:negative={item.stock === 0}>{item.stock}/{item.capacity}</td>
              <td class="number">{formatMoney(item.purchase_price)}</td>
              <td class="number">{formatMoney(item.market_price)}</td>
              <td class="number">{formatMoney(item.sell_price)}</td>
              <td class="number">{formatCoefficient(item.demand_coefficient)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</section>
