<script lang="ts">
  import { gameStore } from "../lib/game.svelte";

  const stores = $derived(gameStore.game?.stores ?? []);

  function describeStock(store: (typeof stores)[number]): { kind: "bad" | "warn" | null; text: string } {
    const empty = store.items.filter((item) => item.stock === 0).length;
    const low = store.items.filter((item) => item.is_low && item.stock > 0).length;

    if (empty > 0) {
      return { kind: "bad", text: `нет ${empty}` };
    }

    if (low > 0) {
      return { kind: "warn", text: `мало ${low}` };
    }

    return { kind: null, text: "склад в порядке" };
  }

  /** Arrow keys move between stores, as in any tab list. */
  function moveFocus(event: KeyboardEvent): void {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;

    if (step === 0 || stores.length === 0) {
      return;
    }

    event.preventDefault();
    const index = stores.findIndex((store) => store.id === gameStore.selectedStore?.id);
    const next = stores[(index + step + stores.length) % stores.length];
    gameStore.selectedStoreId = next.id;
    const list = event.currentTarget as HTMLElement;
    list.querySelector<HTMLButtonElement>(`[data-store="${next.id}"]`)?.focus();
  }
</script>

{#if stores.length > 1}
  <div class="store-tabs" role="tablist" aria-label="Точки" tabindex="-1" onkeydown={moveFocus}>
    {#each stores as store (store.id)}
      {@const stock = describeStock(store)}
      {@const isActive = store.id === gameStore.selectedStore?.id}
      <button
        type="button"
        role="tab"
        data-store={store.id}
        aria-selected={isActive}
        tabindex={isActive ? 0 : -1}
        class:active={isActive}
        onclick={() => (gameStore.selectedStoreId = store.id)}
      >
        <span class="name">🏪 {store.name}</span>
        <span class="meta">
          {#if gameStore.isOpen}
            🚶 {store.arrived_customers}/{store.expected_customers}
          {/if}
          {#if stock.kind}
            <span class="badge {stock.kind}">{stock.text}</span>
          {/if}
        </span>
      </button>
    {/each}
  </div>
{/if}

<style>
  .store-tabs {
    display: flex;
    gap: 0.4rem;
    overflow-x: auto;
    padding-bottom: 0.1rem;
  }

  button {
    display: grid;
    gap: 0.15rem;
    flex: 1 0 auto;
    min-width: 150px;
    text-align: left;
    padding: 0.45rem 0.7rem;
    border-radius: 10px;
  }

  button.active {
    background: var(--color-text);
    border-color: var(--color-text);
    color: #fff;
  }

  .name {
    font-weight: 600;
    white-space: nowrap;
  }

  .meta {
    display: flex;
    gap: 0.4rem;
    align-items: center;
    min-height: 1.2rem;
    font-size: 0.8rem;
    opacity: 0.85;
    white-space: nowrap;
  }
</style>
