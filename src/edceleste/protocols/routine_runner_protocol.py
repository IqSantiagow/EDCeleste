from typing import Protocol


class RoutineRunnerProtocol(Protocol):
    def stop_current_routine(self) -> None:
        """Asks the running routine to stop before its next key, does nothing
        when none runs. Returns at once and may be called from any thread, the
        stop happens on the event loop of the routine. Whoever started the
        routine then gets an exception instead of its result."""
        ...
