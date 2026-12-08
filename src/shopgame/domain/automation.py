"""Restock rules: order a product up to a target level when its stock drops to a threshold."""

from dataclasses import dataclass

from ..rules import STAGE_PROFILES, STAGE_TITLES, Stage
from .errors import ActionRefusedError, InvalidInputError
from .ledger import Ledger
from .state import GameState, RestockRule, Source


@dataclass(frozen=True, slots=True)
class RuleOutcome:
    """What a rule did when it was checked."""

    rule_id: int
    store_id: int
    product_code: str
    fired: bool
    quantity: int
    amount: int
    stock_before: int
    stock_after: int
    refusal: str | None = None


def find_rule(state: GameState, store_id: int, product_code: str) -> RestockRule | None:
    """Return the rule of a store product, if there is one."""
    return next(
        (rule for rule in state.rules.values() if rule.store_id == store_id and rule.product_code == product_code),
        None,
    )


def check_item_rule(state: GameState, ledger: Ledger, store_id: int, product_code: str) -> RuleOutcome | None:
    """Check the rule of one store product right after its stock went down."""

    if (rule := find_rule(state, store_id, product_code)) is None:
        return None

    return check_rule(state, ledger, rule)


def check_all_rules(state: GameState, ledger: Ledger) -> list[RuleOutcome]:
    """Check every rule, for example when the shop opens."""
    rules = sorted(state.rules.values(), key=lambda candidate: candidate.id)
    outcomes = [check_rule(state, ledger, rule) for rule in rules]

    return [outcome for outcome in outcomes if outcome is not None]


def check_rule(state: GameState, ledger: Ledger, rule: RestockRule) -> RuleOutcome | None:
    """Order goods up to the target level if the stock is at or below the threshold.

    The order is cut to the free warehouse space. A rule that cannot pay records a refusal at most once a day and
    stays enabled; it tries again after the next sale of its product.
    """

    if not rule.enabled:
        return None

    store = state.get_store(rule.store_id)
    item = store.get_item(rule.product_code)
    stock_before = item.stock
    target_level = min(rule.target_level, state.profile.capacity)
    quantity = target_level - stock_before

    if stock_before > rule.threshold or quantity <= 0:
        return None

    if rule.refused_day == state.day and not can_pay(state, quantity * item.product.purchase_price):
        return None

    try:
        operation = ledger.deliver(store.id, [(rule.product_code, quantity)], source=Source.RULE, rule_id=rule.id)

    except ActionRefusedError as error:
        refusal_event = ledger.journal.events[-1]
        refusal_event.product_code = rule.product_code
        refusal_event.details |= {"quantity": quantity, "stock": stock_before}
        rule.refused_day = state.day
        state.day_rules_refused += 1

        return RuleOutcome(
            rule_id=rule.id,
            store_id=store.id,
            product_code=rule.product_code,
            fired=False,
            quantity=quantity,
            amount=error.details.get("needed", 0),
            stock_before=stock_before,
            stock_after=stock_before,
            refusal=error.message,
        )

    ledger.journal.events[-1].details |= {
        "quantity": quantity,
        "stock_before": stock_before,
        "stock_after": item.stock,
        "cut_to_capacity": target_level < rule.target_level,
    }
    state.day_rules_fired += 1

    return RuleOutcome(
        rule_id=rule.id,
        store_id=store.id,
        product_code=rule.product_code,
        fired=True,
        quantity=quantity,
        amount=-operation.cash_delta,
        stock_before=stock_before,
        stock_after=item.stock,
    )


def can_pay(state: GameState, amount: int) -> bool:
    """Whether the company can spend the amount now: no debt and enough money."""
    return not state.is_in_debt and state.cash >= amount


def ensure_automation_available(state: GameState) -> None:
    """Refuse rule changes before the stage that unlocks automation."""

    if not state.profile.automation:
        unlock_stage = next(stage for stage in Stage if STAGE_PROFILES[stage].automation)

        raise ActionRefusedError(
            f"Правила автозаказа открываются на этапе «{STAGE_TITLES[unlock_stage]}».",
            unlock_stage=unlock_stage.value,
        )


def validate_rule(state: GameState, rule: RestockRule) -> None:
    """Check rule parameters against the store, the stage and the other rules."""
    ensure_automation_available(state)
    store = state.get_store(rule.store_id)
    store.get_item(rule.product_code)
    capacity = state.profile.capacity

    if rule.threshold < 0:
        raise InvalidInputError("Порог остатка не может быть отрицательным.", field="threshold")

    if rule.target_level <= rule.threshold:
        raise InvalidInputError("Целевой уровень должен быть больше порога.", field="target_level")

    if rule.target_level > capacity:
        raise InvalidInputError(f"Целевой уровень не может превышать вместимость склада ({capacity}).", field="target_level")

    for other in state.rules.values():
        if other.id != rule.id and (other.store_id, other.product_code) == (rule.store_id, rule.product_code):
            raise ActionRefusedError(
                f"Для этого товара в точке уже есть правило #{other.id}: измените его.",
                existing_rule=other.id,
            )


def build_rule(
    state: GameState,
    *,
    rule_id: int,
    store_id: int,
    product_code: str,
    threshold: int,
    target_level: int,
    enabled: bool = True,
) -> RestockRule:
    """Create a validated rule; rule_id is 0 for a rule that has not been stored yet."""
    rule = RestockRule(
        id=rule_id,
        store_id=store_id,
        product_code=product_code,
        threshold=threshold,
        target_level=target_level,
        enabled=enabled,
    )
    validate_rule(state, rule)

    return rule
