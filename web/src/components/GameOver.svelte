<script lang="ts">
  import { formatMoney } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import NewGame from "./NewGame.svelte";

  const game = $derived(gameStore.game);
</script>

{#if game && game.over_day !== null}
  <section class="card over" role="alert" aria-label="Игра окончена">
    <h2>💸 Компания обанкротилась на {game.over_day}-й день</h2>
    <p>
      Касса оставалась в минусе три дня подряд. Долг: <strong class="number">{formatMoney(-game.cash)}</strong>. Этап —
      «{game.stage_title}», точек: {game.stores.length}. Владелец успел забрать себе
      <strong class="number">{formatMoney(game.owner_wallet)}</strong>.
    </p>
    <p class="hint">Действия больше недоступны, но журнал, отчёты и сверка открыты: можно разобрать, что пошло не так.</p>
    <NewGame needsConfirmation={false} />
  </section>
{/if}

<style>
  .over {
    border-color: var(--color-negative);
    background: #fdf1f0;
    display: grid;
    gap: 0.6rem;
  }

  p {
    margin: 0;
  }
</style>
