<script lang="ts">
  import { formatMoney, pluralize } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";

  const summary = $derived(gameStore.lastSummary);
  const run = $derived(gameStore.lastRun);
</script>

{#if summary}
  <section class="card stack" aria-label="Итоги дня">
    <div class="row heading">
      <h2>Итоги дня {summary.day}</h2>
      <button type="button" onclick={() => (gameStore.lastSummary = null)} aria-label="Скрыть итоги">✕</button>
    </div>
    <dl class="figures">
      <div><dt>Выручка</dt><dd class="number">{formatMoney(summary.revenue)}</dd></div>
      <div><dt>Себестоимость</dt><dd class="number">{formatMoney(summary.cost_of_goods_sold)}</dd></div>
      <div><dt>Расходы</dt><dd class="number">{formatMoney(summary.expenses)}</dd></div>
      <div>
        <dt>Прибыль</dt>
        <dd class="number" class:positive={summary.profit > 0} class:negative={summary.profit < 0}>
          {formatMoney(summary.profit)}
        </dd>
      </div>
      <div><dt>Продаж</dt><dd class="number">{summary.sales}</dd></div>
      <div><dt>Ушли без товара</dt><dd class="number">{summary.lost_sales}</dd></div>
    </dl>

    {#if summary.rules_fired > 0 || summary.rules_refused > 0 || summary.demand_changes > 0}
      <p class="hint">
        {#if summary.rules_fired > 0 || summary.rules_refused > 0}
          Автозаказ сработал {summary.rules_fired}
          {pluralize(summary.rules_fired, "раз", "раза", "раз")}{#if summary.rules_refused > 0},
            <span class="negative">отказов {summary.rules_refused}</span>{/if}.
        {/if}
        {#if summary.demand_changes > 0}
          Спрос изменился у {summary.demand_changes}
          {pluralize(summary.demand_changes, "товара", "товаров", "товаров")} — подробности во вкладке «Адаптация».
        {/if}
      </p>
    {/if}

    {#if summary.is_bankrupt}
      <p class="negative"><strong>Компания обанкротилась: касса в минусе третий день подряд.</strong></p>
    {:else if summary.debt_days > 0}
      <p class="negative">Касса в минусе {summary.debt_days}-й день подряд.</p>
    {/if}
  </section>
{:else if run}
  <section class="card stack" aria-label="Итоги прогона">
    <div class="row heading">
      <h2>Прогон: {run.days.length} из {run.requested_days} {pluralize(run.requested_days, "дня", "дней", "дней")}</h2>
      <button type="button" onclick={() => (gameStore.lastRun = null)} aria-label="Скрыть итоги">✕</button>
    </div>
    {#if run.stopped_by_bankruptcy}
      <p class="negative"><strong>Прогон остановлен: компания обанкротилась на {run.days.at(-1)?.day}-й день.</strong></p>
    {/if}
    <dl class="figures">
      <div><dt>Выручка</dt><dd class="number">{formatMoney(run.revenue)}</dd></div>
      <div>
        <dt>Прибыль</dt>
        <dd class="number" class:positive={run.profit > 0} class:negative={run.profit < 0}>{formatMoney(run.profit)}</dd>
      </div>
      <div><dt>Деньги на конец</dt><dd class="number">{formatMoney(run.game.cash)}</dd></div>
    </dl>
    <div class="table-wrap days">
      <table>
        <thead>
          <tr>
            <th>День</th>
            <th class="number">Выручка</th>
            <th class="number">Прибыль</th>
            <th class="number">Продаж</th>
            <th class="number">Упущено</th>
            <th class="number">Автозаказ</th>
            <th class="number">Касса</th>
          </tr>
        </thead>
        <tbody>
          {#each run.days as line (line.day)}
            <tr>
              <td>{line.day}</td>
              <td class="number">{formatMoney(line.revenue)}</td>
              <td class="number" class:negative={line.profit < 0}>{formatMoney(line.profit)}</td>
              <td class="number">{line.sales}</td>
              <td class="number">{line.lost_sales}</td>
              <td class="number">
                {line.rules_fired}{#if line.rules_refused > 0}<span class="negative"> / отказ {line.rules_refused}</span>{/if}
              </td>
              <td class="number" class:negative={line.cash_after < 0}>{formatMoney(line.cash_after)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  </section>
{/if}

<style>
  .heading {
    justify-content: space-between;
  }

  .figures {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
    gap: 0.5rem;
    margin: 0;
  }

  dt {
    font-size: 0.78rem;
    color: var(--color-text-muted);
  }

  dd {
    margin: 0;
    font-weight: 600;
  }

  .days {
    max-height: 260px;
    overflow-y: auto;
  }
</style>
