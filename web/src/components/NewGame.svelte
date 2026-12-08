<script lang="ts">
  import { api } from "../lib/api";
  import { gameStore } from "../lib/game.svelte";

  interface Props {
    needsConfirmation: boolean;
    onDone?: () => void;
  }

  let { needsConfirmation, onDone }: Props = $props();

  let seedText = $state("");

  const seed = $derived(seedText.trim() === "" ? null : Number(seedText));
  const seedError = $derived(
    seed !== null && !(Number.isInteger(seed) && seed >= 0 && seed <= 2147483647) ? "Seed — целое число от 0 до 2147483647." : null,
  );
  const isBusy = $derived(gameStore.busyLabel !== null);

  function confirmLoss(): boolean {
    return !needsConfirmation || confirm("Текущая игра будет удалена без возможности восстановления. Продолжить?");
  }

  async function start(): Promise<void> {
    if (seedError || !confirmLoss()) {
      return;
    }

    const game = await gameStore.run("Начинаем новую игру…", () => api.startGame(seed));

    if (game) {
      gameStore.startNewGame(game);
      onDone?.();
    }
  }

  async function startDemo(): Promise<void> {
    if (!confirmLoss()) {
      return;
    }

    const game = await gameStore.run("Собираем демо: симуляция играет ~60 дней…", () => api.startDemo());

    if (game) {
      gameStore.startNewGame(game);
      onDone?.();
    }
  }
</script>

<div class="stack">
  <form class="row" onsubmit={(event) => { event.preventDefault(); start(); }}>
    <label class="row">
      <span class="hint">Seed (необязательно)</span>
      <input type="text" inputmode="numeric" placeholder="случайный" bind:value={seedText} class="seed" />
    </label>
    <button type="submit" class="primary" disabled={isBusy || seedError !== null}>Новая игра</button>
    <button type="button" onclick={startDemo} disabled={isBusy}>Демо: сразу сеть</button>
  </form>
  {#if seedError}<span class="hint negative">{seedError}</span>{/if}
  <p class="hint">
    Одинаковый seed и одинаковые действия дают одинаковых покупателей. Демо — это игра, которую сыграл сценарий через те
    же правила: этап «Сеть», три точки, правила автозаказа, изменённый спрос.
  </p>
</div>

<style>
  .seed {
    width: 9rem;
  }

  p {
    margin: 0;
  }
</style>
