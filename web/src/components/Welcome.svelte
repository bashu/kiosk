<script lang="ts">
  import NewGame from "./NewGame.svelte";
</script>

<section class="card welcome">
  <span class="logo" aria-hidden="true">🏪</span>
  <h1>От ларька до сети</h1>
  <p>
    Вы начинаете с ларька, 5 000 ₽ и пустых полок. Закупайте товар, назначайте цены и впускайте покупателей. Дорастите
    ларёк до магазина, а магазин — до сети. Следите за кассой: если она три дня подряд в минусе, компания обанкротится.
  </p>
  <NewGame needsConfirmation={false} />
</section>

<style>
  .welcome {
    max-width: 640px;
    margin: 3rem auto;
    display: grid;
    gap: 0.8rem;
    text-align: left;
  }

  .logo {
    font-size: 3rem;
  }

  p {
    margin: 0;
  }
</style>
