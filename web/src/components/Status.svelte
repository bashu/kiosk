<script lang="ts">
  interface Props {
    kind: "loading" | "empty" | "error";
    text: string;
    onRetry?: () => void;
  }

  let { kind, text, onRetry }: Props = $props();
</script>

<div class="status {kind}" role={kind === "error" ? "alert" : "status"}>
  {#if kind === "loading"}
    <span class="spinner" aria-hidden="true"></span>
  {:else if kind === "empty"}
    <span aria-hidden="true">🗂️</span>
  {:else}
    <span aria-hidden="true">⚠️</span>
  {/if}
  <span>{text}</span>
  {#if onRetry}
    <button type="button" onclick={onRetry}>Повторить</button>
  {/if}
</div>

<style>
  .status {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.6rem;
    padding: 0.9rem;
    border-radius: var(--radius);
    background: var(--color-surface-muted);
    color: var(--color-text-muted);
  }

  .status.error {
    background: #f8e1df;
    color: var(--color-negative);
  }

  .spinner {
    width: 1rem;
    height: 1rem;
    border: 2px solid var(--color-border);
    border-top-color: var(--color-accent);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
</style>
