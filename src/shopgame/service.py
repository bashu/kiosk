"""Game commands: load the state, run domain logic, save the result in one transaction.

Every command that changes the game runs under one lock, so concurrent requests never act on stale stock or money.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .domain.automation import build_rule, check_rule, ensure_automation_available
from .domain.day import ClockResult, DaySummary, advance_clock, finish_day, open_shop, play_day, set_speed
from .domain.errors import ActionRefusedError, InvalidInputError, NotFoundError
from .domain.game import (
    DEMO_SEED,
    choose_seed,
    create_game,
    is_demo_complete,
    list_missing_demo_rules,
    plan_demo_day,
)
from .domain.ledger import Ledger
from .domain.state import EventKind, GameState, Journal, RestockRule
from .rules import MAX_RUN_DAYS
from .storage.database import Database
from .storage.repositories import GameRepository, JournalQueries

logger = logging.getLogger(__name__)

REFUSAL_EVENTS = frozenset({EventKind.REFUSED, EventKind.RULE_REFUSED})
DEMO_MAX_DAYS = 150
DEMO_DAYS_AFTER_CHAIN = 10


class GameOverError(ActionRefusedError):
    """The company went bankrupt; only a new game can continue."""

    code = "game_over"


class NoGameError(NotFoundError):
    """No game has been started yet."""

    code = "no_game"


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Results of running several days in a row."""

    days: list[DaySummary]

    @property
    def revenue(self) -> int:
        """Revenue over all days."""
        return sum(day.revenue for day in self.days)

    @property
    def profit(self) -> int:
        """Profit over all days."""
        return sum(day.profit for day in self.days)


def read_clock_ms() -> int:
    """Current wall-clock time in milliseconds; the game clock only uses differences between two readings."""
    return time.time_ns() // 1_000_000


class GameService:
    """Runs game commands against the database.

    The game day runs in real time: before every read and every command the service moves the open day to the
    current moment, so all of them see the same "now".
    """

    def __init__(self, database: Database, clock: Callable[[], int] = read_clock_ms) -> None:
        self.database = database
        self.clock = clock
        # Reentrant, so that the demo script can call other commands while holding it.
        self._lock = threading.RLock()

    def read[ResultType](self, query: Callable[[GameState, JournalQueries], ResultType]) -> ResultType:
        """Move the clock to now, then run a query over the current state and the journal.

        While the shop is closed nothing is written.
        """

        with self._lock, self.database.begin() as session:
            repository = GameRepository(session)
            state = self._load(repository)
            self._advance(repository, state)

            return query(state, JournalQueries(session))

    def catch_up(self) -> ClockResult:
        """Move the clock to now and save what happened; used before every command."""

        with self._lock, self.database.begin() as session:
            repository = GameRepository(session)

            return self._advance(repository, self._load(repository))

    def start_game(self, seed: int | None = None) -> GameState:
        """Delete the current game and start a new one."""
        state = create_game(choose_seed() if seed is None else seed)

        with self._lock:
            self.database.recreate_schema()

            with self.database.begin() as session:
                GameRepository(session).save(state, Journal())

        logger.info("New game started with seed %d", state.seed)

        return state

    def start_demo(self) -> GameState:
        """Start a new game and play it with the scripted demo player until the chain stage and a bit beyond.

        The preset is produced by the same commands a player uses, so it always matches the current game logic.
        """

        with self._lock:
            self.start_game(DEMO_SEED)

            for _day_number in range(DEMO_MAX_DAYS):
                _result, state, _journal = self.execute(plan_demo_day)

                for store_id, product_code, threshold, target_level in list_missing_demo_rules(state):
                    self.create_rule(
                        store_id=store_id, product_code=product_code, threshold=threshold, target_level=target_level
                    )

                if is_demo_complete(state):
                    break

                self.execute(self._play_day)

            else:
                raise RuntimeError(f"Demo script did not reach the chain within {DEMO_MAX_DAYS} days")

            _summary, state = self.run_days(DEMO_DAYS_AFTER_CHAIN)

        logger.info("Demo preset ready on day %d", state.day)

        return state

    def open_shop(self) -> tuple[None, GameState, Journal]:
        """Open the shop: the day starts and customers begin to come."""
        return self.execute(lambda state, journal: open_shop(state, journal, self.clock()))

    def close_day(self) -> tuple[DaySummary, GameState, Journal]:
        """Close the current day now; customers who have not come yet do not come."""
        return self.execute(finish_day)

    def set_speed(self, speed: int) -> tuple[None, GameState, Journal]:
        """Change the speed of the game clock."""
        return self.execute(lambda state, _journal: set_speed(state, speed))

    def run_days(self, days: int) -> tuple[RunSummary, GameState]:
        """Play several days at once, each in its own transaction; the current day is played to its end first.

        If a day fails, the days already closed stay saved and the failed one leaves no trace.
        """

        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= MAX_RUN_DAYS:
            raise InvalidInputError(f"Число дней должно быть от 1 до {MAX_RUN_DAYS}.", max_days=MAX_RUN_DAYS)

        summaries: list[DaySummary] = []
        state: GameState | None = None

        with self._lock:
            for _day_number in range(days):
                summary, state, _journal = self._execute_locked(self._play_day)
                summaries.append(summary)

                if summary.is_bankrupt:
                    break

        logger.info("Ran %d of %d days, now on day %d", len(summaries), days, state.day)

        return RunSummary(days=summaries), state

    def create_rule(self, *, store_id: int, product_code: str, threshold: int, target_level: int) -> RestockRule:
        """Add a restock rule."""

        with self._lock:
            self.catch_up()

            with self.database.begin() as session:
                repository = GameRepository(session)
                state = self._load_active(repository)
                rule = build_rule(
                    state,
                    rule_id=0,
                    store_id=store_id,
                    product_code=product_code,
                    threshold=threshold,
                    target_level=target_level,
                )
                rule.id = repository.insert_rule(rule)
                self._check_new_rule(repository, state, rule)

        return rule

    def update_rule(self, rule_id: int, *, threshold: int, target_level: int, enabled: bool) -> RestockRule:
        """Change the threshold, the target level or the enabled flag of a rule."""

        with self._lock:
            self.catch_up()

            with self.database.begin() as session:
                repository = GameRepository(session)
                state = self._load_active(repository)
                current = state.get_rule(rule_id)
                rule = build_rule(
                    state,
                    rule_id=rule_id,
                    store_id=current.store_id,
                    product_code=current.product_code,
                    threshold=threshold,
                    target_level=target_level,
                    enabled=enabled,
                )
                rule.refused_day = current.refused_day
                repository.update_rule(rule)
                self._check_new_rule(repository, state, rule)

        return rule

    def delete_rule(self, rule_id: int) -> None:
        """Delete a rule; its history stays in the journal."""

        with self._lock:
            self.catch_up()

            with self.database.begin() as session:
                repository = GameRepository(session)
                state = self._load_active(repository)
                ensure_automation_available(state)
                state.get_rule(rule_id)
                repository.delete_rule(rule_id)

    def execute[ResultType](
        self, action: Callable[[GameState, Journal], ResultType]
    ) -> tuple[ResultType, GameState, Journal]:
        """Run a state-changing action under the lock and save it in one transaction."""

        with self._lock:
            return self._execute_locked(action)

    def _execute_locked[ResultType](
        self, action: Callable[[GameState, Journal], ResultType]
    ) -> tuple[ResultType, GameState, Journal]:
        """Catch up with the clock, then run an action in one transaction.

        On refusal only the refusal events are kept and the state changes of the action are discarded; what the clock
        did before the action stays saved.
        """
        self.catch_up()
        refusal: ActionRefusedError | None = None

        with self.database.begin() as session:
            repository = GameRepository(session)
            state = self._load_active(repository)
            journal = Journal()

            try:
                result = action(state, journal)

            except ActionRefusedError as error:
                refusal = error
                repository.append_journal(
                    Journal(events=[event for event in journal.events if event.kind in REFUSAL_EVENTS])
                )

            else:
                repository.save(state, journal)

        if refusal is not None:
            raise refusal

        return result, state, journal

    def _play_day(self, state: GameState, journal: Journal) -> DaySummary:
        """Play the current day at once."""
        return play_day(state, journal, self.clock())

    def _advance(self, repository: GameRepository, state: GameState) -> ClockResult:
        """Move an open day of a running game to now and save the result."""

        if not state.is_open or state.is_over:
            return ClockResult(visits=[], summary=None)

        journal = Journal()
        result = advance_clock(state, journal, self.clock())
        repository.save(state, journal)

        return result

    @staticmethod
    def _check_new_rule(repository: GameRepository, state: GameState, rule: RestockRule) -> None:
        """Check a created or changed rule at once: the stock may already be at the threshold."""
        state.rules[rule.id] = rule
        journal = Journal()
        check_rule(state, Ledger(state, journal), rule)
        repository.save(state, journal)

    @classmethod
    def _load_active(cls, repository: GameRepository) -> GameState:
        """Load the state of a game that has not ended."""
        state = cls._load(repository)

        if state.is_over:
            raise GameOverError(
                f"Игра окончена: компания обанкротилась на {state.over_day}-й день. Начните новую игру.",
                over_day=state.over_day,
            )

        return state

    @staticmethod
    def _load(repository: GameRepository) -> GameState:
        """Load the state or report that there is no game."""

        if (state := repository.load_state()) is None:
            raise NoGameError("Игра ещё не начата.")

        return state
