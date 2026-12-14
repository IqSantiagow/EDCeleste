import asyncio
import logging

from edceleste.protocols.routine_protocol import RoutineProtocol
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.models.routine_result import RoutineResult

logger = logging.getLogger(__name__)


class RoutineException(Exception):
    """The runner refuses to start a routine. The message is the reason for the
    pilot, PerformGameAction turns it into an error ToolReturn."""


class RoutineStoppedByPilotException(Exception):
    """The pilot stopped the running routine with push-to-talk. Not a failure of
    the routine: LLMService ends the turn on it and does not ask the LLM again.
    The message says which routine was stopped."""


class RoutineRunner:
    _current_routine: RoutineProtocol | None = None
    # Set by run_routine() before _current_routine, so it exists whenever a
    # routine runs
    _event_loop: asyncio.AbstractEventLoop

    def __init__(self, routines: dict[RoutineName, RoutineProtocol]) -> None:
        self._routines = routines

    async def run_routine(
        self, name: RoutineName, arguments: dict[str, str] | None = None
    ) -> RoutineResult:
        """Runs the routine of that name until it ends and returns its result,
        arguments are handed to the routine as they are.
        Only one routine runs at a time. Raises RoutineException, with nothing
        pressed, when another one is running, the name has no routine or the
        routine says it cannot start (the message is its reason). Errors of the
        routine are raised as they are, the runner is free again after them.
        When stop_current_routine() stops it, the stop is logged and the caller
        gets RoutineStoppedByPilotException instead of a result. A cancellation
        of the caller itself (the app closes) stays asyncio.CancelledError."""
        if self._current_routine is not None:
            raise RoutineException("Another routine is already running.")

        if name not in self._routines:
            raise RoutineException(f"Routine '{name}' not found.")

        reason = self._routines[name].get_reason_it_cannot_start()
        if reason is not None:
            raise RoutineException(reason)

        self._event_loop = asyncio.get_running_loop()
        self._current_routine = self._routines[name]

        try:
            return await self._current_routine.run(arguments)
        except asyncio.CancelledError:
            caller = asyncio.current_task()
            if caller is not None and caller.cancelling():
                raise
            logger.info("Routine '%s' was interrupted by the pilot", name)
            raise RoutineStoppedByPilotException(
                f"The pilot stopped the {name} routine with push-to-talk "
                "before it finished."
            ) from None
        finally:
            self._current_routine = None

    def stop_current_routine(self) -> None:
        """Asks the running routine to stop before its next key (a key held
        right now is let go), does nothing when none runs. Safe
        to call from any thread (the hotkey runs on the keyboard thread): the
        stop is handed to the event loop of the routine. The runner is free again
        once run_routine() has ended, its caller then gets
        RoutineStoppedByPilotException."""
        routine = self._current_routine
        if routine is not None:
            self._event_loop.call_soon_threadsafe(routine.stop)
