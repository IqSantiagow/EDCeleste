from typing import Protocol

from edceleste.services.models.routine_result import RoutineResult


class RoutineProtocol(Protocol):
    def get_reason_it_cannot_start(self) -> str | None:
        """Presses nothing. One sentence for the pilot saying why the routine
        cannot start now, None when it can. Raises KeyError when the
        keybindings are not loaded."""
        ...

    async def run(self, arguments: dict[str, str] | None = None) -> RoutineResult:
        """Operates the game until the routine ends and returns what happened,
        also when the game gave no answer. arguments holds what a routine needs
        besides its name, a routine that needs nothing ignores it. Raises
        RuntimeError when the routine cannot go on."""
        ...

    def stop(self) -> None:
        """Cancels the running routine, does nothing when it is not running."""
        ...
