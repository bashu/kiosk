<script lang="ts">
  import { formatMoney, PRODUCT_ICONS } from "../lib/format";
  import { gameStore, type SceneVisit } from "../lib/game.svelte";

  const FACES = ["🧑", "👩", "👨", "🧓", "👵", "🧑‍🦱", "👩‍🦰", "👨‍🦳"];
  const WALK_DURATION_MS = 2600;

  const store = $derived(gameStore.selectedStore);
  const walkers = $derived(
    gameStore.sceneVisits
      .filter((visit) => visit.event.store_id === store?.id)
      .map((visit) => ({ ...visit, ...describe(visit) })),
  );
  const scheduled = new Set<number>();

  function describe(visit: SceneVisit): { face: string; isSale: boolean; label: string; lane: number } {
    const event = visit.event;
    const code = event.product_code ?? "";
    const icon = PRODUCT_ICONS[code] ?? "📦";
    const quantity = Number(event.details.quantity ?? 1);
    const isSale = event.kind === "sale";
    const label = isSale
      ? `${icon} ×${quantity} · +${formatMoney(Number(event.details.amount ?? 0))}`
      : `нет ${icon} ${gameStore.productName(code)} ×${quantity}`;

    // Three lanes at different heights, so that bubbles of customers walking together do not overlap.
    return { face: FACES[visit.key % FACES.length], isSale, label, lane: visit.key % 3 };
  }

  // Every customer leaves the scene after the walk; visits of other stores leave at once.
  $effect(() => {
    for (const visit of gameStore.sceneVisits) {
      if (scheduled.has(visit.key)) {
        continue;
      }

      scheduled.add(visit.key);
      const delay = visit.event.store_id === store?.id ? WALK_DURATION_MS : 0;
      setTimeout(() => {
        gameStore.forgetVisit(visit.key);
        scheduled.delete(visit.key);
      }, delay);
    }
  });
</script>

{#if store}
  <section class="card scene" aria-label="Сцена магазина">
    <div class="sign">
      <span class="awning" aria-hidden="true"></span>
      <h2>{store.name}</h2>
      <span class="muted">
        {#if gameStore.isOpen}
          покупателей сегодня: {store.arrived_customers} из {store.expected_customers}
          {#if gameStore.hiddenVisits > 0}
            <span class="badge" title="Пришли с прошлого обновления, но не поместились на сцену">
              ещё +{gameStore.hiddenVisits}{#if (gameStore.game?.stores.length ?? 1) > 1}&nbsp;в сети{/if}
            </span>
          {/if}
        {:else}
          магазин закрыт
        {/if}
      </span>
    </div>

    <div class="shop">
      <ul class="shelves" aria-label="Полки">
        {#each store.items as item (item.product_code)}
          <li class="shelf" class:low={item.is_low} class:empty={item.stock === 0}>
            <span class="icon" aria-hidden="true">{PRODUCT_ICONS[item.product_code] ?? "📦"}</span>
            <span class="name">{item.name}</span>
            <span class="number stock">{item.stock}/{item.capacity}</span>
            <span class="bar" aria-hidden="true">
              <span style:width="{Math.min(100, (item.stock / item.capacity) * 100)}%"></span>
            </span>
          </li>
        {/each}
      </ul>

      <div class="street" aria-live="polite">
        <span class="counter" aria-hidden="true">🧾</span>
        {#each walkers as walker (walker.key)}
          <div class="walker" class:sale={walker.isSale} class:lost={!walker.isSale} style:bottom="{8 + walker.lane * 22}%" style:--lane={walker.lane}>
            <span class="bubble">{walker.label}</span>
            <span class="face" aria-hidden="true">{walker.isSale ? walker.face : "😕"}</span>
          </div>
        {/each}
        {#if walkers.length === 0}
          <span class="quiet hint">
            {gameStore.isOpen ? "У прилавка пока никого" : "Откройте магазин, и покупатели начнут приходить"}
          </span>
        {/if}
      </div>
    </div>
  </section>
{/if}

<style>
  .scene {
    display: grid;
    gap: 0.75rem;
    overflow: hidden;
  }

  .sign {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.25rem 0.75rem;
    padding-top: 0.9rem;
  }

  .awning {
    position: absolute;
    inset: -1rem -1rem auto;
    height: 0.7rem;
    background: repeating-linear-gradient(90deg, var(--color-accent) 0 24px, #fff6ea 24px 48px);
  }

  .shop {
    display: grid;
    grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
    gap: 0.75rem;
  }

  .shelves {
    list-style: none;
    margin: 0;
    padding: 0.5rem;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(118px, 1fr));
    gap: 0.4rem;
    background: #efe2c8;
    border-radius: var(--radius);
  }

  .shelf {
    display: grid;
    grid-template-columns: auto 1fr;
    grid-template-areas:
      "icon name"
      "icon stock"
      "bar bar";
    gap: 0 0.35rem;
    padding: 0.35rem 0.45rem;
    background: var(--color-surface);
    border-radius: 6px;
    border-bottom: 3px solid #b99b6b;
    font-size: 0.82rem;
  }

  .shelf.low {
    border-bottom-color: var(--color-warning);
  }

  .shelf.empty {
    opacity: 0.6;
    border-bottom-color: var(--color-negative);
  }

  .icon {
    grid-area: icon;
    font-size: 1.5rem;
  }

  .name {
    grid-area: name;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .stock {
    grid-area: stock;
    color: var(--color-text-muted);
  }

  .bar {
    grid-area: bar;
    height: 4px;
    margin-top: 0.25rem;
    background: var(--color-surface-muted);
    border-radius: 2px;
    overflow: hidden;
  }

  .bar span {
    display: block;
    height: 100%;
    background: var(--color-positive);
    transition: width 0.4s;
  }

  .shelf.low .bar span {
    background: var(--color-warning);
  }

  .street {
    position: relative;
    min-height: 170px;
    border-radius: var(--radius);
    background: linear-gradient(#fdf6ea 0 70%, #d9c9aa 70% 100%);
    overflow: hidden;
  }

  .counter {
    position: absolute;
    right: 0.6rem;
    bottom: 22%;
    font-size: 1.8rem;
  }

  .quiet {
    position: absolute;
    left: 0.75rem;
    top: 0.75rem;
  }

  .walker {
    position: absolute;
    left: -3rem;
    display: grid;
    justify-items: center;
    gap: 0.2rem;
    animation: walk-in-out 2.6s ease-in-out forwards;
  }

  .face {
    font-size: 2rem;
  }

  .bubble {
    font-size: 0.75rem;
    padding: 0.1rem 0.4rem;
    border-radius: 999px;
    background: #e3f1e7;
    color: var(--color-positive);
    white-space: nowrap;
  }

  .walker.lost .bubble {
    background: #f8e1df;
    color: var(--color-negative);
  }

  @keyframes walk-in-out {
    0% {
      left: -3rem;
      opacity: 0;
    }

    15% {
      opacity: 1;
    }

    45%,
    65% {
      left: calc(100% - 7rem);
    }

    100% {
      left: -3rem;
      opacity: 0;
    }
  }

  /* With reduced motion customers do not walk: they fade in at the counter and fade out, side by side. */
  @media (prefers-reduced-motion: reduce) {
    .walker {
      left: calc(100% - 7rem - var(--lane) * 3rem);
      animation: appear-at-counter 2.6s ease-in-out forwards !important;
    }
  }

  @keyframes appear-at-counter {
    0%,
    100% {
      opacity: 0;
    }

    15%,
    80% {
      opacity: 1;
    }
  }

  @media (max-width: 640px) {
    .shop {
      grid-template-columns: 1fr;
    }

    .street {
      min-height: 130px;
    }
  }
</style>
