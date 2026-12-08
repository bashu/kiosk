<script lang="ts">
  import { api, type EventKind, type EventPage } from "../lib/api";
  import { describeEvent, getEventTone } from "../lib/events";
  import { EVENT_KIND_TITLES } from "../lib/format";
  import { gameStore } from "../lib/game.svelte";
  import Status from "./Status.svelte";

  interface Props {
    onOpenOperation: (operationId: number) => void;
  }

  let { onOpenOperation }: Props = $props();

  const KINDS_WITHOUT_SALES = (Object.keys(EVENT_KIND_TITLES) as EventKind[]).filter((kind) => kind !== "sale");
  const PAGE_SIZE = 30;

  let includeSales = $state(false);
  let page = $state(1);
  let feed = $state<EventPage | null>(null);
  let error = $state<string | null>(null);
  let isLoading = $state(false);

  async function load(): Promise<void> {
    isLoading = true;
    error = null;

    try {
      feed = await api.listEvents({ kinds: includeSales ? undefined : KINDS_WITHOUT_SALES, page, page_size: PAGE_SIZE });
    } catch (loadError) {
      error = loadError instanceof Error ? loadError.message : String(loadError);
    } finally {
      isLoading = false;
    }
  }

  $effect(() => {
    void gameStore.revision;
    void includeSales;
    void page;
    load();
  });

  const pageCount = $derived(feed ? Math.max(1, Math.ceil(feed.total_count / PAGE_SIZE)) : 1);
</script>

<section class="stack" aria-label="Лента событий">
  <div class="row heading">
    <label class="row"><input type="checkbox" bind:checked={includeSales} onchange={() => (page = 1)} /> показывать продажи</label>
    {#if feed}<span class="hint">всего {feed.total_count}</span>{/if}
  </div>

  {#if error}
    <Status kind="error" text={error} onRetry={load} />
  {:else if !feed && isLoading}
    <Status kind="loading" text="Загружаем события…" />
  {:else if feed && feed.rows.length === 0}
    <Status kind="empty" text="Событий пока нет: примите поставку и откройте магазин." />
  {:else if feed}
    <ol class="feed" class:dim={isLoading}>
      {#each feed.rows as event (event.id)}
        <li class={getEventTone(event)}>
          <span class="day number">д.{event.day}</span>
          <span class="kind">{EVENT_KIND_TITLES[event.kind as EventKind] ?? event.kind}</span>
          <span class="text">
            {#if event.store_id && (gameStore.game?.stores.length ?? 0) > 1}
              <span class="muted">{gameStore.storeName(event.store_id)}:</span>
            {/if}
            {describeEvent(event, (code) => gameStore.productName(code))}
          </span>
          {#if event.operation_id}
            <button type="button" class="link" onclick={() => onOpenOperation(event.operation_id!)}>
              операция #{event.operation_id}
            </button>
          {/if}
        </li>
      {/each}
    </ol>
    <div class="row pager">
      <button type="button" onclick={() => (page -= 1)} disabled={page <= 1}>←</button>
      <span class="hint">стр. {page} из {pageCount}</span>
      <button type="button" onclick={() => (page += 1)} disabled={page >= pageCount}>→</button>
    </div>
  {/if}
</section>

<style>
  .heading {
    justify-content: space-between;
  }

  .feed {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.3rem;
  }

  .feed.dim {
    opacity: 0.6;
  }

  li {
    display: grid;
    grid-template-columns: 3rem 9.5rem 1fr auto;
    gap: 0.5rem;
    align-items: baseline;
    padding: 0.35rem 0.5rem;
    border-left: 3px solid var(--color-border);
    background: var(--color-surface);
    border-radius: 6px;
    font-size: 0.88rem;
  }

  li.positive {
    border-left-color: var(--color-positive);
  }

  li.negative {
    border-left-color: var(--color-negative);
  }

  .kind {
    font-weight: 600;
  }

  .link {
    border: none;
    background: none;
    padding: 0;
    color: var(--color-info);
    text-decoration: underline;
    font-size: 0.82rem;
  }

  @media (max-width: 640px) {
    li {
      grid-template-columns: 2.6rem 1fr;
    }

    .text,
    .link {
      grid-column: 1 / -1;
    }
  }
</style>
