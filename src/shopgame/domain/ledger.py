"""Posting operations: the only place where stock and money change.

Every method checks the whole operation first and changes the state only when it can be applied completely.
"""

from collections.abc import Iterable

from ..rules import PRODUCTS_BY_CODE
from .errors import ActionRefusedError, InvalidInputError
from .money import ensure_positive_amount, format_amount
from .state import (
    Event,
    EventKind,
    GameState,
    Journal,
    Operation,
    OperationKind,
    OperationLine,
    Source,
)


class OutOfStockError(ActionRefusedError):
    """The store does not have enough of the product."""

    code = "out_of_stock"


class InsufficientFundsError(ActionRefusedError):
    """Company money does not cover the operation."""

    code = "insufficient_funds"


class DebtError(ActionRefusedError):
    """Company money is negative, so purchases and withdrawals are blocked."""

    code = "debt"


class CapacityError(ActionRefusedError):
    """The delivery does not fit into the store's warehouse."""

    code = "capacity"


class Ledger:
    """Posts operations to the state and records them in the journal."""

    def __init__(self, state: GameState, journal: Journal) -> None:
        self.state = state
        self.journal = journal

    def deliver(
        self,
        store_id: int,
        quantities: Iterable[tuple[str, int]],
        *,
        source: Source = Source.PLAYER,
        rule_id: int | None = None,
    ) -> Operation:
        """Receive goods from the supplier: stock goes up, company money goes down by the purchase cost."""
        state = self.state
        store = state.get_store(store_id)
        capacity = state.profile.capacity
        lines: list[OperationLine] = []

        for product_code, quantity in self._merge_quantities(quantities):
            item = store.get_item(product_code)

            if (free_space := capacity - item.stock) < quantity:
                raise CapacityError(
                    f"«{item.product.name}» не поместится на склад: можно заказать не больше {max(free_space, 0)} шт.",
                    product=product_code,
                    max_quantity=max(free_space, 0),
                )

            purchase_price = item.product.purchase_price
            lines.append(OperationLine(product_code, quantity, purchase_price, purchase_price * quantity))

        total = sum(line.amount for line in lines)
        self._ensure_can_spend(total, store_id=store_id, source=source, rule_id=rule_id, purpose="поставку")

        for line in lines:
            store.items[line.product_code].stock += line.quantity_delta

        operation = Operation(
            kind=OperationKind.DELIVERY,
            day=state.day,
            store_id=store_id,
            source=source,
            cash_delta=-total,
            rule_id=rule_id,
            title="Поставка" if rule_id is None else f"Автозаказ по правилу #{rule_id}",
            lines=lines,
        )

        return self._post(operation, EventKind.DELIVERY if rule_id is None else EventKind.RULE_FIRED)

    def order(self, store_id: int, lines: Iterable[tuple[str, int | None]]) -> Operation:
        """Order goods for a player; a quantity of None means "up to the warehouse capacity right now".

        Products that are already full are left out; if nothing is left, the order is refused.
        """
        store = self.state.get_store(store_id)
        capacity = self.state.profile.capacity
        quantities: list[tuple[str, int]] = []

        for product_code, quantity in lines:
            if quantity is None:
                quantity = capacity - store.get_item(product_code).stock

            if quantity > 0:
                quantities.append((product_code, quantity))

        if not quantities:
            raise CapacityError("Склад уже заполнен: заказывать нечего.", max_quantity=0)

        return self.deliver(store_id, quantities)

    def sell(self, store_id: int, product_code: str, quantity: int) -> Operation:
        """Sell to a customer at the store's current price: stock goes down, company money goes up."""
        state = self.state
        store = state.get_store(store_id)
        item = store.get_item(product_code)
        self._ensure_quantity(quantity)

        if item.stock < quantity:
            raise OutOfStockError(
                f"«{item.product.name}» нет в нужном количестве: нужно {quantity}, на складе {item.stock}.",
                product=product_code,
                needed=quantity,
                available=item.stock,
            )

        amount = item.sell_price * quantity
        unit_cost = item.product.purchase_price
        item.stock -= quantity
        item.sold_today += 1
        state.day_revenue += amount
        state.day_cost += unit_cost * quantity
        line = OperationLine(product_code, -quantity, item.sell_price, amount, unit_cost)
        operation = Operation(
            kind=OperationKind.SALE,
            day=state.day,
            store_id=store_id,
            source=Source.CUSTOMER,
            cash_delta=amount,
            title="Продажа",
            lines=[line],
        )

        return self._post(operation, EventKind.SALE)

    def charge_expense(self, store_id: int, title: str, amount: int) -> Operation:
        """Pay a mandatory expense; it is charged even if company money goes below zero."""
        ensure_positive_amount(amount)
        self.state.get_store(store_id)
        self.state.day_expenses += amount
        operation = Operation(
            kind=OperationKind.EXPENSE,
            day=self.state.day,
            store_id=store_id,
            source=Source.SYSTEM,
            cash_delta=-amount,
            title=title,
        )

        return self._post(operation, EventKind.EXPENSE)

    def invest(self, store_id: int | None, title: str, amount: int) -> Operation:
        """Spend company money on growth; refused when money is short."""
        ensure_positive_amount(amount)
        self._ensure_can_spend(amount, store_id=store_id, source=Source.PLAYER, rule_id=None, purpose=title.lower())
        operation = Operation(
            kind=OperationKind.INVESTMENT,
            day=self.state.day,
            store_id=store_id,
            source=Source.PLAYER,
            cash_delta=-amount,
            title=title,
        )

        return self._post(operation, None)

    def withdraw(self, amount: int) -> Operation:
        """Move money from the company to the owner's wallet."""

        try:
            ensure_positive_amount(amount)

        except ValueError as error:
            raise InvalidInputError("Сумма изъятия должна быть больше нуля.") from error

        self._ensure_can_spend(amount, store_id=None, source=Source.PLAYER, rule_id=None, purpose="изъятие")
        operation = Operation(
            kind=OperationKind.WITHDRAWAL,
            day=self.state.day,
            store_id=None,
            source=Source.PLAYER,
            cash_delta=-amount,
            owner_delta=amount,
            title="Изъятие владельцем",
        )

        return self._post(operation, EventKind.WITHDRAWAL)

    def _post(self, operation: Operation, event_kind: EventKind | None) -> Operation:
        """Apply the money effect and record the operation with its event."""
        self.state.cash += operation.cash_delta
        self.state.owner_wallet += operation.owner_delta
        self.journal.operations.append(operation)

        if event_kind is not None:
            details: dict[str, object] = {"amount": abs(operation.cash_delta), "title": operation.title}
            product_code = None

            if len(operation.lines) == 1:
                product_code = operation.lines[0].product_code
                details["quantity"] = abs(operation.lines[0].quantity_delta)

            event = Event(
                kind=event_kind,
                day=operation.day,
                store_id=operation.store_id,
                product_code=product_code,
                rule_id=operation.rule_id,
                details=details,
                operation=operation,
            )
            self.journal.add_event(event)

        return operation

    def _ensure_can_spend(
        self,
        amount: int,
        *,
        store_id: int | None,
        source: Source,
        rule_id: int | None,
        purpose: str,
    ) -> None:
        """Refuse spending when the company is in debt or the money is short, recording the refusal."""
        available = self.state.cash

        if self.state.is_in_debt:
            error: ActionRefusedError = DebtError(
                f"Касса в долге ({format_amount(available)}): {purpose} невозможно, пока долг не погашен.",
                needed=amount,
                available=available,
            )

        elif amount > available:
            error = InsufficientFundsError(
                f"Не хватает денег на {purpose}: нужно {format_amount(amount)}, доступно {format_amount(available)}.",
                needed=amount,
                available=available,
            )

        else:
            return

        refusal = Event(
            kind=EventKind.RULE_REFUSED if rule_id is not None else EventKind.REFUSED,
            day=self.state.day,
            store_id=store_id,
            rule_id=rule_id,
            details={"reason": error.code, "needed": amount, "available": available, "message": error.message},
        )
        self.journal.add_event(refusal)

        raise error

    @staticmethod
    def _ensure_quantity(quantity: int) -> None:
        """Refuse a quantity that is not a positive whole number."""

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise InvalidInputError(f"Количество должно быть целым и больше нуля, получено {quantity!r}.")

    @classmethod
    def _merge_quantities(cls, quantities: Iterable[tuple[str, int]]) -> list[tuple[str, int]]:
        """Validate delivery lines and merge repeated products."""
        merged: dict[str, int] = {}

        for product_code, quantity in quantities:
            cls._ensure_quantity(quantity)

            if product_code not in PRODUCTS_BY_CODE:
                raise InvalidInputError(f"Неизвестный товар «{product_code}».", product=product_code)

            merged[product_code] = merged.get(product_code, 0) + quantity

        if not merged:
            raise InvalidInputError("В поставке нет ни одного товара.")

        return list(merged.items())
