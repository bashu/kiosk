"""Expected game errors: refusals the player sees, not programming errors."""


class GameError(Exception):
    """An action the game refuses; the message is shown to the player as is."""

    code = "game_error"

    def __init__(self, message: str, **details: object) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(GameError):
    """The requested store, product or rule does not exist."""

    code = "not_found"


class InvalidInputError(GameError):
    """A parameter is outside the allowed range."""

    code = "invalid_input"


class ActionRefusedError(GameError):
    """The action is valid in form but the game state does not allow it now."""

    code = "refused"
