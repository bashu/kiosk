<script lang="ts">
  import { api, type PeriodReport, type Reconciliation } from "../lib/api";
  import { formatMoney } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import Status from "./Status.svelte";

  const currentDay = $derived(gameStore.game?.day ?? 1);

  let dayFrom = $state(1);
  let dayTo = $state<number | null>(null);
  let storeId = $state<number | null>(null);
  let report = $state<PeriodReport | null>(null);
  let reportError = $state<string | null>(null);
  let reconciliation = $state<Reconciliation | null>(null);
  let reconciliationError = $state<string | null>(null);
  let showAllLines = $state(false);

  async function loadReport(): Promise<void> {
    reportError = null;

    try {
      report = await api.readReport(dayFrom, dayTo ?? currentDay, storeId);
    } catch (error) {
      reportError = error instanceof Error ? error.message : String(error);
    }
  }

  async function loadReconciliation(): Promise<void> {
    reconciliationError = null;

    try {
      reconciliation = await api.readReconciliation();
    } catch (error) {
      reconciliationError = error instanceof Error ? error.message : String(error);
    }
  }

  $effect(() => {
    void gameStore.revision;
    loadReport();
    loadReconciliation();
  });

  const shownLines = $derived(
    reconciliation ? (showAllLines ? reconciliation.lines : reconciliation.lines.filter((line) => !line.matches || line.store_id === null)) : [],
  );
</script>

<section class="stack" aria-label="Отчёты и сверка">
  <div class="card stack">
    <h3>Отчёт за период</h3>
    <form class="row" onsubmit={(event) => { event.preventDefault(); loadReport(); }}>
      <label class="row">с дня <input type="number" min="1" bind:value={dayFrom} class="short" /></label>
      <label class="row">по <input type="number" min="1" bind:value={dayTo} placeholder={String(currentDay)} class="short" /></label>
      <select bind:value={storeId} aria-label="Точка">
        <option value={null}>вся сеть</option>
        {#each gameStore.game?.stores ?? [] as store (store.id)}
          <option value={store.id}>{store.name}</option>
        {/each}
      </select>
      <button type="submit">Показать</button>
    </form>

    {#if reportError}
      <Status kind="error" text={reportError} onRetry={loadReport} />
    {:else if !report}
      <Status kind="loading" text="Считаем отчёт…" />
    {:else}
      <div class="columns">
        <table>
          <caption>Прибыль, дни {report.day_from}–{report.day_to}</caption>
          <tbody>
            <tr><td>Выручка</td><td class="number">{formatMoney(report.revenue)}</td></tr>
            <tr><td>− Себестоимость проданного</td><td class="number">{formatMoney(report.cost_of_goods_sold)}</td></tr>
            <tr><td>− Расходы (аренда, зарплата)</td><td class="number">{formatMoney(report.expenses)}</td></tr>
            <tr class="total">
              <td>= Прибыль</td>
              <td class="number" class:positive={report.profit > 0} class:negative={report.profit < 0}>{formatMoney(report.profit)}</td>
            </tr>
            <tr><td class="muted">Продаж / ушли без товара</td><td class="number">{report.sales_count} / {report.lost_sales_count}</td></tr>
          </tbody>
        </table>
        <table>
          <caption>Движение денег компании</caption>
          <tbody>
            {#if report.opening_cash !== null}
              <tr><td>Остаток на начало</td><td class="number">{formatMoney(report.opening_cash)}</td></tr>
            {/if}
            <tr><td>+ Выручка</td><td class="number">{formatMoney(report.revenue)}</td></tr>
            <tr><td>− Закупки</td><td class="number">{formatMoney(report.purchases)}</td></tr>
            <tr><td>− Расходы</td><td class="number">{formatMoney(report.expenses)}</td></tr>
            <tr><td>− Вложения в развитие</td><td class="number">{formatMoney(report.investments)}</td></tr>
            <tr><td>− Забрал владелец</td><td class="number">{formatMoney(report.withdrawals)}</td></tr>
            {#if report.closing_cash !== null}
              <tr class="total"><td>= Остаток на конец</td><td class="number">{formatMoney(report.closing_cash)}</td></tr>
            {:else}
              <tr><td colspan="2" class="hint">Деньги общие для сети, поэтому остатки на начало и конец есть только у отчёта по всей сети.</td></tr>
            {/if}
          </tbody>
        </table>
      </div>
      <p class="hint">
        Прибыль считает, сколько бизнес заработал: выручку минус закупочную стоимость именно проданных товаров и минус
        расходы. Закупка товара впрок, вложения в развитие и деньги, которые забрал владелец, на прибыль не влияют, но
        видны в движении денег.
      </p>
    {/if}
  </div>

  <div class="card stack">
    <div class="row between">
      <h3>Сверка журнала с текущим состоянием</h3>
      <button type="button" onclick={loadReconciliation}>Пересчитать</button>
    </div>
    {#if reconciliationError}
      <Status kind="error" text={reconciliationError} onRetry={loadReconciliation} />
    {:else if !reconciliation}
      <Status kind="loading" text="Пересчитываем журнал…" />
    {:else}
      <p>
        {#if reconciliation.matches}
          <span class="badge ok">✓ Всё сходится</span>
        {:else}
          <span class="badge bad">✗ Есть расхождения</span>
        {/if}
        <span class="hint">
          Деньги, кошелёк владельца и {reconciliation.lines.length - 2} остатков пересчитаны из всех операций журнала.
        </span>
      </p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Значение</th><th>Точка</th><th>Товар</th><th class="number">По журналу</th><th class="number">Сейчас</th><th></th></tr>
          </thead>
          <tbody>
            {#each shownLines as line, index (index)}
              <tr class:mismatch={!line.matches}>
                <td>{line.title}</td>
                <td>{line.store_id ? gameStore.storeName(line.store_id) : "—"}</td>
                <td>{line.product_code ? gameStore.productName(line.product_code) : "—"}</td>
                <td class="number">{line.product_code ? line.journal_value : formatMoney(line.journal_value)}</td>
                <td class="number">{line.product_code ? line.state_value : formatMoney(line.state_value)}</td>
                <td>{line.matches ? "✓" : "✗"}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      <label class="row"><input type="checkbox" bind:checked={showAllLines} /> показать все остатки</label>
    {/if}
  </div>
</section>

<style>
  .short {
    width: 5rem;
  }

  .between {
    justify-content: space-between;
  }

  .columns {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 1rem;
  }

  caption {
    text-align: left;
    font-weight: 600;
    padding-bottom: 0.3rem;
  }

  tr.total td {
    font-weight: 700;
    border-top: 2px solid var(--color-text);
  }

  tr.mismatch td {
    background: #f8e1df;
  }

  p {
    margin: 0;
  }
</style>
