from edceleste.protocols.routine_protocol import RoutineProtocol
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.models.routine_result import RoutineResult


class RoutineException(Exception):
    """The runner refuses to start a routine. The message is the reason for the
    pilot, PerformGameAction turns it into an error ToolReturn."""


class RoutineRunner:
    _current_routine: RoutineProtocol | None = None

    def __init__(self, routines: dict[RoutineName, RoutineProtocol]) -> None:
        self._routines = routines

    async def run_routine(self, name: RoutineName) -> RoutineResult:
        """Runs the routine of that name until it ends and returns its result.
        Only one routine runs at a time. Raises RoutineException, with nothing
        pressed, when another one is running, the name has no routine or the
        routine says it cannot start (the message is its reason). Errors of the
        routine are raised as they are, the runner is free again after them.
        When stop_current_routine() stops it, the caller gets asyncio.CancelledError
        instead of a result."""
        if self._current_routine is not None:
            raise RoutineException("Another routine is already running.")

        if name not in self._routines:
            raise RoutineException(f"Routine '{name}' not found.")

        reason = self._routines[name].get_reason_it_cannot_start()
        if reason is not None:
            raise RoutineException(reason)

        self._current_routine = self._routines[name]

        try:
            return await self._current_routine.run()
        finally:
            self._current_routine = None

    def stop_current_routine(self) -> None:
        """Asks the running routine to stop, does nothing when none runs. The
        runner is free again once run_routine() has ended. The caller of
        run_routine() gets asyncio.CancelledError, not a result."""
        if self._current_routine is not None:
            self._current_routine.stop()
