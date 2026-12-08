<script lang="ts">
  import { formatMoney, pluralize } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";

  const game = $derived(gameStore.game);
  let flashKey = $state(0);
  let previousCash: number | null = null;
  let cashChange = $state(0);

  $effect(() => {
    const cash = gameStore.game?.cash;

    if (cash === undefined) {
      return;
    }

    if (previousCash !== null && cash !== previousCash) {
      cashChange = cash - previousCash;
      flashKey += 1;
    }

    previousCash = cash;
  });
</script>

{#if game}
  <header class="header">
    <div class="title">
      <span class="logo" aria-hidden="true">🏪</span>
      <div>
        <h1>От ларька до сети</h1>
        <div class="muted">
          День {game.day} · этап «{game.stage_title}» · seed {game.seed}
        </div>
      </div>
    </div>

    <dl class="kpis">
      <div class="kpi" class:debt={game.is_in_debt}>
        <dt>Деньги компании</dt>
        <dd class="number">
          {formatMoney(game.cash)}
          {#key flashKey}
            {#if cashChange !== 0}
              <span class="flash" class:positive={cashChange > 0} class:negative={cashChange < 0}>
                {cashChange > 0 ? "+" : "−"}{formatMoney(Math.abs(cashChange))}
              </span>
            {/if}
          {/key}
        </dd>
      </div>
      <div class="kpi">
        <dt>Кошелёк владельца</dt>
        <dd class="number">{formatMoney(game.owner_wallet)}</dd>
      </div>
      <div class="kpi">
        <dt>Выручка сегодня</dt>
        <dd class="number">{formatMoney(game.day_revenue)}</dd>
      </div>
      <div class="kpi">
        <dt>Расходы сегодня</dt>
        <dd class="number">{formatMoney(game.day_expenses)}</dd>
      </div>
      <div class="kpi">
        <dt>Прибыль сегодня</dt>
        <dd class="number" class:positive={game.day_profit > 0} class:negative={game.day_profit < 0}>
          {formatMoney(game.day_profit)}
        </dd>
      </div>
      <div class="kpi">
        <dt>Прибыльных дней подряд</dt>
        <dd class="number">{game.profitable_streak}</dd>
      </div>
    </dl>

    {#if game.days_to_bankruptcy !== null}
      <p class="debt-warning" role="alert">
        Касса в долге: закупки и изъятия остановлены. Если при закрытии дня касса останется в минусе ещё
        {game.days_to_bankruptcy}
        {pluralize(game.days_to_bankruptcy, "день", "дня", "дней")}, компания обанкротится. Продайте остатки товара, чтобы
        выйти в плюс.
      </p>
    {/if}
  </header>
{/if}

<style>
  .header {
    display: grid;
    gap: 0.75rem;
  }

  .title {
    display: flex;
    gap: 0.75rem;
    align-items: center;
  }

  .logo {
    font-size: 2.2rem;
  }

  .kpis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 0.5rem;
    margin: 0;
  }

  .kpi {
    background: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: var(--radius);
    padding: 0.5rem 0.75rem;
  }

  .kpi.debt {
    border-color: var(--color-negative);
    background: #fbeceb;
  }

  .kpi.debt dd {
    color: var(--color-negative);
  }

  dt {
    font-size: 0.78rem;
    color: var(--color-text-muted);
  }

  dd {
    margin: 0;
    font-size: 1.1rem;
    font-weight: 600;
    position: relative;
  }

  .flash {
    position: absolute;
    right: 0;
    top: -1.1rem;
    font-size: 0.8rem;
    animation: float-up 1.6s ease-out forwards;
  }

  @keyframes float-up {
    from {
      opacity: 1;
      transform: translateY(0.6rem);
    }

    to {
      opacity: 0;
      transform: translateY(-0.4rem);
    }
  }

  /* With reduced motion the change fades in place: the player still sees it, nothing moves. */
  @media (prefers-reduced-motion: reduce) {
    .flash {
      animation: fade-in-out 1.6s ease-out forwards !important;
    }
  }

  @keyframes fade-in-out {
    from {
      opacity: 1;
    }

    to {
      opacity: 0;
    }
  }

  .debt-warning {
    margin: 0;
    padding: 0.6rem 0.8rem;
    border-radius: var(--radius);
    background: #f8e1df;
    color: var(--color-negative);
    font-weight: 500;
  }
</style>
