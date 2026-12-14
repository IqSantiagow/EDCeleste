import asyncio
import time

from edceleste.services.models.game_stats import GameStatsSnapshot
from edceleste.services.models.game_events import (
    DockingCancelledEvent,
    DockingDeniedEvent,
    DockingGrantedEvent,
    DockingRequestedEvent,
    DockingTimeoutEvent,
    GameScreen,
)
from edceleste.services.models.keybinds_model import EdAction, RoutineAction
from edceleste.protocols.keybinds_protocol import KeybindsProtocol
from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.services.models.routine_result import RoutineResult


KEYS_OF_THE_DOCKING_ROUTINE: list[EdAction | RoutineAction] = [
    RoutineAction.FOCUS_LEFT_PANEL,
    RoutineAction.CYCLE_PREVIOUS_PANEL,
    RoutineAction.UI_LEFT,
    RoutineAction.UI_RIGHT,
    RoutineAction.UI_SELECT,
    EdAction.UI_FOCUS,
]

DockingAnswerEvent = (
    DockingGrantedEvent
    | DockingDeniedEvent
    | DockingCancelledEvent
    | DockingTimeoutEvent
)

SCREENS_THE_DOCKING_ROUTINE_CAN_START_FROM = [
    GameScreen.COCKPIT,
    GameScreen.LEFT_PANEL,
    GameScreen.RIGHT_PANEL,
    GameScreen.COMMS_PANEL,
    GameScreen.ROLE_PANEL,
]


class RequestDockingRoutine:
    _game_state_snapshot: GameStatsSnapshot
    _current_run: asyncio.Task | None = None
    _event_listener: asyncio.Task | None = None

    _docking_requested: bool = False
    _station_answer: DockingAnswerEvent | None = None

    def __init__(
        self, keybinds_service: KeybindsProtocol, game_state_service: GameStateProtocol
    ) -> None:
        self._keybinds_service = keybinds_service
        self._game_state_service = game_state_service

    def get_reason_it_cannot_start(self) -> str | None:
        """Checks the keybindings and the latest game stats, presses nothing.
        In this order: a key of the routine has no keyboard binding, the ship is
        docked, landed, in supercruise or in a hyperspace jump, the screen is
        not the cockpit or a panel (also while the screen is still unknown).
        Returns one sentence for the pilot, or None when the routine can start.
        Raises KeyError when the keybindings are not loaded."""
        for key in KEYS_OF_THE_DOCKING_ROUTINE:
            if not self._keybinds_service.is_bound(key):
                return f"{key.value} is not bound to a keyboard key."

        game_stats = self._game_state_service.get_game_stats()
        blocking_states = {
            "docked": game_stats.navigation.is_docked,
            "landed": game_stats.ship.is_landed,
            "in supercruise": game_stats.navigation.is_in_supercruise,
            "in a hyperspace jump": game_stats.navigation.is_in_fsd_jump,
        }
        for state_name, is_ship_in_this_state in blocking_states.items():
            if is_ship_in_this_state:
                return f"Docking request unavailable: the ship is {state_name}."

        screen = game_stats.player.screen
        if screen not in SCREENS_THE_DOCKING_ROUTINE_CAN_START_FROM:
            return f"Docking request unavailable: the screen is {screen.value}."

        return None

    async def _remember_docking_events_from_journal(self) -> None:
        """Background task of run(), cancelled when run() ends (the only way it
        ends). Reads the journal events from the game state service. Sets
        _docking_requested for DockingRequested and keeps the whole event of the
        station's answer (granted, denied, cancelled or timed out) in
        _station_answer, so the result can name the pad or the reason. The other
        steps only read them. A second answer replaces the first. Events
        written before run() started are not seen. An error of the journal
        stream ends the task and nothing reports it. Nothing is pressed or
        published."""
        while True:
            async for event in self._game_state_service.stream_journal_events():
                if isinstance(event, DockingRequestedEvent):
                    self._docking_requested = True
                if isinstance(event, DockingAnswerEvent):
                    self._station_answer = event

    async def open_panel_try_tabs_and_wait_for_station_answer(self) -> RoutineResult:
        """Open the left panel, request docking on the tab that is open, then on
        up to 6 more tabs, and stop pressing keys as soon as the journal shows a
        request or an answer of the station. Then wait for the answer and close
        the panel. When no tab produced a docking event the result says that no
        station answered.
        Raises RuntimeError when the left panel cannot be opened or is closed
        before a key press. Then the panel is not closed by this method."""
        await self.open_left_panel()

        await self.press_request_docking_keys()
        await asyncio.sleep(1)
        for _ in range(6):
            if self._journal_showed_a_request_or_an_answer():
                break
            await self.switch_to_previous_tab_and_press_request_docking_keys()
            await asyncio.sleep(1)

        result = await self.wait_for_station_answer()
        await self.close_left_panel()
        return result

    def _journal_showed_a_request_or_an_answer(self) -> bool:
        """True when the journal showed a docking request or any answer of the
        station since run() started, so no more tabs should be tried."""
        return self._docking_requested or self._station_answer is not None

    async def wait_for_station_answer(self) -> RoutineResult:
        """Waits up to 10 seconds, only when a DockingRequested was seen and no
        answer came yet. With no request seen it does not wait at all. Returns a
        RoutineResult with the message:
        - "Docking granted at <station>, landing pad <n>" or "Docking denied:
          <reason of the game>". Both have ship_already_says_it set, because the
          ship says granted and denied by itself, but not the pad or the reason.
        - "Docking request cancelled" when the game cancelled the request.
        - "Docking request timed out" when the game timed it out, or a request
          was seen and 10 seconds passed with no answer.
        - "No station answered the docking request." when no request was seen.
        Presses nothing."""
        wait_started_at = time.time()
        while (
            self._docking_requested
            and self._station_answer is None
            and time.time() - wait_started_at < 10
        ):
            await asyncio.sleep(0.5)

        answer = self._station_answer
        if isinstance(answer, DockingGrantedEvent):
            return RoutineResult(
                f"Docking granted at {answer.StationName}, "
                f"landing pad {answer.LandingPad}",
                ship_already_says_it=True,
            )
        if isinstance(answer, DockingDeniedEvent):
            return RoutineResult(
                f"Docking denied: {answer.Reason}", ship_already_says_it=True
            )
        if isinstance(answer, DockingCancelledEvent):
            return RoutineResult("Docking request cancelled")
        if self._docking_requested or isinstance(answer, DockingTimeoutEvent):
            return RoutineResult("Docking request timed out")
        return RoutineResult("No station answered the docking request.")

    async def switch_to_previous_tab_and_press_request_docking_keys(self) -> None:
        """One try on one tab: switches the left panel to the previous tab, then
        presses the keys that request docking there. The answer of the station is
        not read here. Raises RuntimeError when the left panel is closed before
        a key press."""
        await self.select_previous_tab()
        await self.press_request_docking_keys()

    async def run(self, arguments: dict[str, str] | None = None) -> RoutineResult:
        """Ignores arguments. Runs the whole routine: starts the journal
        listener, runs the steps of
        open_panel_try_tabs_and_wait_for_station_answer() as one task and returns
        its result. Resets the docking flags and stops the listener at the end,
        also after an error or a stop().
        Does not check the start conditions, RoutineRunner calls
        get_reason_it_cannot_start() before it. Raises RuntimeError when it is
        already running, the left panel cannot be opened or is closed before a
        key press, and GameWindowNotFoundException when the game window is gone
        (as the key presser raises it). After
        stop() the cancelled task raises asyncio.CancelledError out of run(),
        there is no result. RoutineRunner refuses a second routine earlier, the
        check here guards only a direct second call."""
        if self._current_run is not None and not self._current_run.done():
            raise RuntimeError("Request docking routine is already running")
        self._event_listener = asyncio.create_task(
            self._remember_docking_events_from_journal()
        )

        self._current_run = asyncio.create_task(
            self.open_panel_try_tabs_and_wait_for_station_answer()
        )

        try:
            return await self._current_run
        finally:
            if self._event_listener is not None:
                self._event_listener.cancel()
            self._event_listener = None
            self._current_run = None
            self._docking_requested = False
            self._station_answer = None

    async def open_left_panel(self) -> None:
        """Presses the key that opens the left panel (held 0.2 s), unless it is
        open already, then waits 1.5 s for the game to write the new screen and
        reads it. Raises RuntimeError("Failed to focus left panel") when the
        screen is still not the left panel."""
        self.remember_latest_game_stats()

        if self._game_state_snapshot.player.screen != GameScreen.LEFT_PANEL:
            await self._keybinds_service.press_keys_for_action_or_routine(
                RoutineAction.FOCUS_LEFT_PANEL, hold_seconds=0.2
            )
            await asyncio.sleep(1.5)
            self.remember_latest_game_stats()
        if self._game_state_snapshot.player.screen != GameScreen.LEFT_PANEL:
            raise RuntimeError("Failed to focus left panel")

    async def press_key_in_left_panel(self, action: RoutineAction) -> None:
        """Read the screen again and hold the key for 0.2 s only when the left
        panel is still open. Otherwise press nothing and raise RuntimeError.
        The screen comes from Status.json, so it can lag about a second."""
        self.remember_latest_game_stats()
        if self._game_state_snapshot.player.screen != GameScreen.LEFT_PANEL:
            raise RuntimeError("Left panel was closed, docking routine stopped")
        await self._keybinds_service.press_keys_for_action_or_routine(
            action, hold_seconds=0.2
        )

    async def select_previous_tab(self) -> None:
        """Presses the key that switches the left panel to the previous tab,
        then waits 0.2 s. It does not read the new tab back. Raises RuntimeError
        when the left panel is closed before the key press."""
        await self.press_key_in_left_panel(RoutineAction.CYCLE_PREVIOUS_PANEL)
        await asyncio.sleep(0.2)

    async def press_request_docking_keys(self) -> None:
        """Presses menu left, menu right and select, one after another with 0.2 s
        between them (each key held 0.2 s), which requests docking on the open
        tab. Whether the station got the request shows only in the journal, the
        listener sets the flags. Raises RuntimeError when the left panel is
        closed before a key press."""
        await self.press_key_in_left_panel(RoutineAction.UI_LEFT)
        await asyncio.sleep(0.2)
        await self.press_key_in_left_panel(RoutineAction.UI_RIGHT)
        await asyncio.sleep(0.2)
        await self.press_key_in_left_panel(RoutineAction.UI_SELECT)

    async def close_left_panel(self) -> None:
        """Return to the cockpit with the UI focus binding. Presses nothing
        when the left panel is no longer open."""
        self.remember_latest_game_stats()
        if self._game_state_snapshot.player.screen != GameScreen.LEFT_PANEL:
            return
        await self._keybinds_service.press_keys_for_action_or_routine(
            EdAction.UI_FOCUS, hold_seconds=0.2
        )

    def stop(self) -> None:
        """Cancels the running routine and the journal listener, so no more keys
        are pressed. Does nothing when the routine is not running. The panel is
        left as it is."""
        if self._current_run is not None and not self._current_run.done():
            self._current_run.cancel()
            self._current_run = None
        if self._event_listener is not None and not self._event_listener.done():
            self._event_listener.cancel()
            self._event_listener = None

    def remember_latest_game_stats(self) -> None:
        """Asks the game state service for the latest game stats (the screen
        comes from Status.json, up to a second old) and stores them in
        _game_state_snapshot. Called before every screen check of the steps, so
        the field has no value before the first call."""
        self._game_state_snapshot = self._game_state_service.get_game_stats()
