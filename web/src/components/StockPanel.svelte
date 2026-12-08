<script lang="ts">
  import { api, type Item } from "../lib/api";
  import { formatCoefficient, formatMoney, parseRubles, PRODUCT_ICONS, toRublesInput } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";

  let priceDrafts = $state<Record<string, string>>({});

  const game = $derived(gameStore.game);
  const store = $derived(gameStore.selectedStore);
  const isBusy = $derived(gameStore.busyLabel !== null);
  const fillAllCost = $derived(
    (store?.items ?? []).reduce((total, item) => total + item.purchase_price * (item.capacity - item.stock), 0),
  );
  const fillAllReason = $derived(
    fillAllCost === 0 ? "Склад уже заполнен." : explainCost(fillAllCost),
  );

  /** Why an order of this cost cannot be placed now, or null. The server has the final word. */
  function explainCost(cost: number): string | null {
    if (gameStore.isOver) {
      return "Игра окончена.";
    }

    if (game?.is_in_debt) {
      return "Касса в долге: поставки остановлены.";
    }

    if (game && cost > game.cash) {
      return `Не хватает денег: нужно ${formatMoney(cost)}, в кассе ${formatMoney(game.cash)}.`;
    }

    return null;
  }

  function explainOrder(item: Item, quantity: number | null): string | null {
    const free = item.capacity - item.stock;

    if (free === 0) {
      return "Склад полон.";
    }

    if (quantity !== null && quantity > free) {
      return `Поместится только ${free} шт.`;
    }

    return explainCost(item.purchase_price * (quantity ?? free));
  }

  async function order(item: Item, quantity: number | null): Promise<void> {
    if (!store) {
      return;
    }

    const line =
      quantity === null ? { product_code: item.product_code, fill: true as const } : { product_code: item.product_code, quantity };
    const result = await gameStore.run("Принимаем поставку…", () => api.deliver(store.id, [line]));

    if (result) {
      gameStore.applyResult(result);
    }
  }

  async function fillAll(): Promise<void> {
    if (!store) {
      return;
    }

    const lines = store.items
      .filter((item) => item.stock < item.capacity)
      .map((item) => ({ product_code: item.product_code, fill: true as const }));
    const result = await gameStore.run("Заполняем склад…", () => api.deliver(store.id, lines));

    if (result) {
      gameStore.applyResult(result);
    }
  }

  function priceLimits(item: Item): { lowest: number; highest: number } {
    const product = gameStore.catalog.find((candidate) => candidate.code === item.product_code);

    return { lowest: product?.min_price ?? item.purchase_price, highest: product?.max_price ?? item.purchase_price * 3 };
  }

  async function savePrice(item: Item): Promise<void> {
    const draft = priceDrafts[item.product_code];
    const price = draft === undefined ? null : parseRubles(draft);

    if (!store || price === null || price === item.sell_price) {
      delete priceDrafts[item.product_code];

      return;
    }

    const result = await gameStore.run("Меняем цену…", () => api.setPrice(store.id, item.product_code, price));

    if (result) {
      gameStore.applyResult(result);
    }

    delete priceDrafts[item.product_code];
  }
</script>

{#if game && store}
  <section class="card stack" aria-label="Склад и цены">
    <div class="row heading">
      <h2>Склад и цены · {store.name}</h2>
      <div class="row">
        <button
          type="button"
          class="primary"
          onclick={fillAll}
          disabled={isBusy || fillAllReason !== null}
          title={fillAllReason ?? `Заказать всё до полного за ${formatMoney(fillAllCost)}`}
        >
          🚚 Дополнить всё до полного · {formatMoney(fillAllCost)}
        </button>
      </div>
    </div>
    {#if fillAllReason && fillAllCost > 0}
      <span class="hint negative">{fillAllReason}</span>
    {/if}

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Товар</th>
            <th class="number">Остаток</th>
            <th class="number">Закупка</th>
            <th class="number">Цена продажи</th>
            <th class="number">Спрос</th>
            <th>Заказать</th>
          </tr>
        </thead>
        <tbody>
          {#each store.items as item (item.product_code)}
            {@const limits = priceLimits(item)}
            <tr class:low={item.is_low}>
              <td>{PRODUCT_ICONS[item.product_code] ?? "📦"} {item.name}</td>
              <td class="number">
                {item.stock}<span class="muted">/{item.capacity}</span>
                {#if item.stock === 0}<span class="badge bad">нет</span>{:else if item.is_low}<span class="badge warn">мало</span>{/if}
              </td>
              <td class="number">{formatMoney(item.purchase_price)}</td>
              <td class="number">
                <input
                  class="price"
                  type="text"
                  inputmode="decimal"
                  aria-label="Цена продажи: {item.name}"
                  title="От {formatMoney(limits.lowest)} до {formatMoney(limits.highest)}; рыночная {formatMoney(item.market_price)}"
                  value={priceDrafts[item.product_code] ?? toRublesInput(item.sell_price)}
                  oninput={(event) => (priceDrafts[item.product_code] = event.currentTarget.value)}
                  onchange={() => savePrice(item)}
                  disabled={isBusy || gameStore.isOver}
                />
              </td>
              <td class="number" title="Коэффициент спроса (адаптация)">{formatCoefficient(item.demand_coefficient)}</td>
              <td>
                <div class="order">
                  {#each [5, 10, null] as quantity (quantity ?? "fill")}
                    {@const reason = explainOrder(item, quantity)}
                    {@const amount = quantity ?? item.capacity - item.stock}
                    <button
                      type="button"
                      onclick={() => order(item, quantity)}
                      disabled={isBusy || reason !== null}
                      title={reason ?? `Заказать ${amount} шт. за ${formatMoney(item.purchase_price * amount)}`}
                      aria-label="{quantity === null ? 'До полного' : `+${quantity}`}: {item.name}"
                    >
                      {quantity === null ? "до полного" : `+${quantity}`}
                    </button>
                  {/each}
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>

    <p class="hint">
      Поставка приходит сразу и оплачивается по закупочной цене, даже посреди дня.
      Цена продажи — от 1× до 3× закупочной. Цена выше рыночной отпугивает покупателей, ниже — привлекает. Изменение
      сохраняется, когда поле теряет фокус или нажат Enter.
    </p>
  </section>
{/if}

<style>
  .heading {
    justify-content: space-between;
  }

  .price {
    width: 6rem;
    text-align: right;
  }

  .order {
    display: flex;
    gap: 0.25rem;
  }

  .order button {
    padding: 0.3rem 0.5rem;
    font-size: 0.85rem;
    white-space: nowrap;
  }

  tr.low td:first-child {
    font-weight: 600;
  }

  .badge {
    margin-left: 0.3rem;
  }
</style>
