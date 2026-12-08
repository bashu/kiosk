<script lang="ts">
  import ActionBar from "./components/ActionBar.svelte";
  import DayReport from "./components/DayReport.svelte";
  import DemandPanel from "./components/DemandPanel.svelte";
  import EventFeed from "./components/EventFeed.svelte";
  import GameOver from "./components/GameOver.svelte";
  import GrowthPanel from "./components/GrowthPanel.svelte";
  import Header from "./components/Header.svelte";
  import ItemsTable from "./components/ItemsTable.svelte";
  import NewGame from "./components/NewGame.svelte";
  import OperationsTable from "./components/OperationsTable.svelte";
  import ReportsPanel from "./components/ReportsPanel.svelte";
  import RulesPanel from "./components/RulesPanel.svelte";
  import Scene from "./components/Scene.svelte";
  import Status from "./components/Status.svelte";
  import StockPanel from "./components/StockPanel.svelte";
  import StoreTabs from "./components/StoreTabs.svelte";
  import Welcome from "./components/Welcome.svelte";
  import { gameStore } from "./lib/game.svelte";

  type Tab = "feed" | "operations" | "items" | "reports" | "growth" | "rules" | "demand" | "game";

  const TABS: { id: Tab; title: string }[] = [
    { id: "feed", title: "События" },
    { id: "operations", title: "Операции" },
    { id: "items", title: "Товары" },
    { id: "reports", title: "Отчёты и сверка" },
    { id: "growth", title: "Развитие" },
    { id: "rules", title: "Автозаказ" },
    { id: "demand", title: "Адаптация" },
    { id: "game", title: "Игра" },
  ];

  let activeTab = $state<Tab>("feed");
  let focusOperationId = $state<number | null>(null);

  gameStore.load();

  function openOperation(operationId: number): void {
    focusOperationId = operationId;
    activeTab = "operations";
  }
</script>

<div class="page">
  {#if gameStore.isLoading && !gameStore.game}
    <Status kind="loading" text="Загружаем игру…" />
  {:else if gameStore.loadError}
    <Status kind="error" text={gameStore.loadError} onRetry={() => gameStore.load()} />
  {:else if gameStore.hasNoGame}
    <Welcome />
  {:else if gameStore.game}
    <Header />
    <GameOver />

    <div class="layout">
      <div class="main stack">
        <ActionBar />
        <StoreTabs />
        <Scene />
        <DayReport />
        <StockPanel />
      </div>

      <aside class="side card">
        <div class="tabs" role="tablist" aria-label="Разделы">
          {#each TABS as tab (tab.id)}
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              class:active={activeTab === tab.id}
              onclick={() => (activeTab = tab.id)}
            >
              {tab.title}
              {#if tab.id === "growth" && gameStore.game.growth.can_advance}<span class="dot" aria-label="можно перейти"></span>{/if}
            </button>
          {/each}
        </div>
        <div class="tab-body" role="tabpanel">
          {#if activeTab === "feed"}
            <EventFeed onOpenOperation={openOperation} />
          {:else if activeTab === "operations"}
            <OperationsTable bind:focusOperationId />
          {:else if activeTab === "items"}
            <ItemsTable />
          {:else if activeTab === "reports"}
            <ReportsPanel />
          {:else if activeTab === "growth"}
            <GrowthPanel />
          {:else if activeTab === "rules"}
            <RulesPanel />
          {:else if activeTab === "demand"}
            <DemandPanel />
          {:else}
            <NewGame needsConfirmation={true} onDone={() => (activeTab = "feed")} />
          {/if}
        </div>
      </aside>
    </div>
  {/if}

  {#if gameStore.busyLabel}
    <div class="busy" role="status"><span class="spinner" aria-hidden="true"></span>{gameStore.busyLabel}</div>
  {/if}

  {#if gameStore.notice}
    <div class="notice {gameStore.notice.kind}" role="alert">
      <span>{gameStore.notice.text}</span>
      <button type="button" onclick={() => (gameStore.notice = null)} aria-label="Закрыть сообщение">✕</button>
    </div>
  {/if}
</div>

<style>
  .page {
    max-width: 1480px;
    margin: 0 auto;
    padding: 1rem;
    display: grid;
    gap: 1rem;
  }

  .layout {
    display: grid;
    grid-template-columns: minmax(0, 7fr) minmax(0, 6fr);
    gap: 1rem;
    align-items: start;
  }

  .side {
    display: grid;
    gap: 0.75rem;
    position: sticky;
    top: 1rem;
    max-height: calc(100vh - 2rem);
    overflow: auto;
  }

  .tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem;
  }

  .tabs button {
    padding: 0.35rem 0.65rem;
    font-size: 0.88rem;
    position: relative;
  }

  .tabs button.active {
    background: var(--color-text);
    border-color: var(--color-text);
    color: #fff;
  }

  .dot {
    display: inline-block;
    width: 0.45rem;
    height: 0.45rem;
    margin-left: 0.25rem;
    border-radius: 50%;
    background: var(--color-positive);
    vertical-align: middle;
  }

  .busy,
  .notice {
    position: fixed;
    left: 50%;
    transform: translateX(-50%);
    z-index: 10;
    display: flex;
    gap: 0.6rem;
    align-items: center;
    max-width: min(92vw, 640px);
    padding: 0.6rem 0.9rem;
    border-radius: var(--radius);
    box-shadow: var(--shadow);
  }

  .busy {
    top: 0.75rem;
    background: var(--color-text);
    color: #fff;
  }

  .notice {
    bottom: 1rem;
    background: var(--color-surface);
    border: 1px solid var(--color-border);
  }

  .notice.error {
    border-color: var(--color-negative);
    color: var(--color-negative);
    background: #fdf1f0;
  }

  .notice button {
    border: none;
    background: none;
    padding: 0.1rem 0.3rem;
  }

  .spinner {
    width: 1rem;
    height: 1rem;
    border: 2px solid rgb(255 255 255 / 35%);
    border-top-color: #fff;
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }

  @media (max-width: 1024px) {
    .layout {
      grid-template-columns: minmax(0, 1fr);
    }

    .side {
      position: static;
      max-height: none;
    }
  }

  @media (max-width: 640px) {
    .page {
      padding: 0.6rem;
    }
  }
</style>
