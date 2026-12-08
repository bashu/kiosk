"""A controllable wall clock for tests of the real-time game day."""


class FakeClock:
    """A wall clock in milliseconds that moves only when a test moves it."""

    def __init__(self, start_ms: int = 1_000_000) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, milliseconds: int) -> None:
        """Move the clock forward."""
        self.now_ms += milliseconds
