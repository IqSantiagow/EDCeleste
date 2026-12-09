import asyncio
import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from edceleste.adapters.tools.routines.request_docking_routine import (
    RequestDockingRoutine,
)
from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.protocols.keybinds_protocol import KeybindsProtocol
from edceleste.services.models.game_events import (
    DockingCancelledEvent,
    DockingDeniedEvent,
    DockingGrantedEvent,
    DockingRequestedEvent,
    DockingTimeoutEvent,
    GameScreen,
)
from edceleste.services.models.keybinds_model import EdAction, RoutineAction
from edceleste.services.models.routine_result import RoutineResult
from tests.use_cases.dashboard.game_stats_fixtures import (
    make_game_stats_snapshot,
    make_navigation_stats,
    make_player_stats,
    make_ship_stats,
)

ROUTINE_MODULE = "edceleste.adapters.tools.routines.request_docking_routine"

# The first try is on the tab that is open, the next ones switch the tab first
REQUEST_KEYS = [
    RoutineAction.UI_LEFT,
    RoutineAction.UI_RIGHT,
    RoutineAction.UI_SELECT,
]
ROUND_ON_THE_NEXT_TAB = [RoutineAction.CYCLE_PREVIOUS_PANEL, *REQUEST_KEYS]

LANDING_PAD = 12
DENIAL_REASON = "NoSpace"

DOCKING_EVENT_CLASSES = {
    "DockingRequested": DockingRequestedEvent,
    "DockingGranted": DockingGrantedEvent,
    "DockingDenied": DockingDeniedEvent,
    "DockingCancelled": DockingCancelledEvent,
    "DockingTimeout": DockingTimeoutEvent,
}


def make_docking_event(event_name: str):
    """The journal event of that name, with the pad or the reason when it has one."""
    extra_fields = {
        "DockingGranted": {"LandingPad": LANDING_PAD},
        "DockingDenied": {"Reason": DENIAL_REASON},
    }
    return DOCKING_EVENT_CLASSES[event_name](
        event=event_name,
        timestamp=datetime(2026, 2, 20, 19, 40),
        StationName="Galileo",
        StationType="Coriolis",
        MarketID=128016384,
        **extra_fields.get(event_name, {}),
    )


GRANTED_RESULT = RoutineResult(
    f"Docking granted at Galileo, landing pad {LANDING_PAD}",
    ship_already_says_it=True,
)
DENIED_RESULT = RoutineResult(
    f"Docking denied: {DENIAL_REASON}", ship_already_says_it=True
)


class FakeGame:
    """Plays the key presser, the game state and the journal. Time only moves
    when the routine sleeps."""

    def __init__(self):
        self.screen = GameScreen.LEFT_PANEL
        self.focus_key_opens_left_panel = True
        self.key_that_closes_the_panel = None
        self.pressed_keys = []
        self.seconds_passed = 0.0
        self.journal = asyncio.Queue()
        # (seconds after the first select, journal event name)
        self.station_answers = []
        # seconds after the first select, None = the pilot never closes it
        self.pilot_closes_panel_after = None
        self._scheduled = []
        self._real_sleep = asyncio.sleep

    def get_game_stats(self):
        return make_game_stats_snapshot(player=make_player_stats(screen=self.screen))

    async def stream_journal_events(self):
        while True:
            yield await self.journal.get()

    async def press_keys_for_action_or_routine(self, action, hold_seconds=0.0):
        self.pressed_keys.append(action)

        if action == RoutineAction.FOCUS_LEFT_PANEL and self.focus_key_opens_left_panel:
            self.screen = GameScreen.LEFT_PANEL
        if action == self.key_that_closes_the_panel:
            self.screen = GameScreen.COCKPIT
        if action == RoutineAction.UI_SELECT:
            self._schedule_what_happens_after_select()

    async def sleep(self, seconds):
        self.seconds_passed += seconds
        for due_at, what_happens in list(self._scheduled):
            if due_at <= self.seconds_passed:
                self._scheduled.remove((due_at, what_happens))
                what_happens()
        # lets the journal listener of the routine read the new events
        await self._real_sleep(0)
        await self._real_sleep(0)

    def _schedule_what_happens_after_select(self):
        for delay, event_name in self.station_answers:
            self._schedule(delay, self._write_to_journal(event_name))
        self.station_answers = []

        if self.pilot_closes_panel_after is not None:
            self._schedule(self.pilot_closes_panel_after, self._close_panel)
            self.pilot_closes_panel_after = None

    def _schedule(self, delay, what_happens):
        self._scheduled.append((self.seconds_passed + delay, what_happens))

    def _write_to_journal(self, event_name):
        return lambda: self.journal.put_nowait(make_docking_event(event_name))

    def _close_panel(self):
        self.screen = GameScreen.COCKPIT


class TestRequestDockingRoutine(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.game = FakeGame()
        self.routine = RequestDockingRoutine(
            keybinds_service=self.game, game_state_service=self.game
        )

        sleep_patch = patch.object(asyncio, "sleep", self.game.sleep)
        clock_patch = patch(
            f"{ROUTINE_MODULE}.time", Mock(time=lambda: self.game.seconds_passed)
        )
        sleep_patch.start()
        clock_patch.start()
        self.addCleanup(sleep_patch.stop)
        self.addCleanup(clock_patch.stop)

    async def test_stops_pressing_keys_when_docking_is_granted_at_once(self):
        self.game.station_answers = [(0, "DockingRequested"), (0, "DockingGranted")]

        result = await self.routine.run()

        self.assertEqual(result, GRANTED_RESULT)
        self.assertEqual(self.game.pressed_keys, [*REQUEST_KEYS, EdAction.UI_FOCUS])

    async def test_waits_for_a_late_grant_without_pressing_more_keys(self):
        self.game.station_answers = [(0, "DockingRequested"), (4, "DockingGranted")]

        result = await self.routine.run()

        self.assertEqual(result, GRANTED_RESULT)
        self.assertEqual(self.game.pressed_keys, [*REQUEST_KEYS, EdAction.UI_FOCUS])

    async def test_returns_denied_when_denial_comes_without_a_request(self):
        self.game.station_answers = [(0, "DockingDenied")]

        result = await self.routine.run()

        self.assertEqual(result, DENIED_RESULT)
        self.assertEqual(self.game.pressed_keys, [*REQUEST_KEYS, EdAction.UI_FOCUS])

    async def test_returns_timed_out_when_no_answer_follows_the_request(self):
        self.game.station_answers = [(0, "DockingRequested")]

        result = await self.routine.run()

        self.assertEqual(result, RoutineResult("Docking request timed out"))
        self.assertEqual(self.game.pressed_keys, [*REQUEST_KEYS, EdAction.UI_FOCUS])

    async def test_tries_the_open_tab_and_six_more_and_says_no_station_answered(
        self,
    ):
        result = await self.routine.run()

        self.assertEqual(
            result, RoutineResult("No station answered the docking request.")
        )
        self.assertEqual(
            self.game.pressed_keys,
            [*REQUEST_KEYS, *ROUND_ON_THE_NEXT_TAB * 6, EdAction.UI_FOCUS],
        )

    async def test_tries_the_next_tab_when_the_open_tab_gets_no_reaction(self):
        self.game.station_answers = [(1.5, "DockingRequested"), (1.5, "DockingGranted")]

        result = await self.routine.run()

        self.assertEqual(result, GRANTED_RESULT)
        self.assertEqual(
            self.game.pressed_keys,
            [*REQUEST_KEYS, *ROUND_ON_THE_NEXT_TAB, EdAction.UI_FOCUS],
        )

    async def test_reports_the_landing_pad_and_the_station_of_a_grant(self):
        self.game.station_answers = [(0, "DockingRequested"), (0, "DockingGranted")]

        result = await self.routine.run()

        self.assertIn("Galileo", result.message)
        self.assertIn(f"landing pad {LANDING_PAD}", result.message)

    async def test_reports_the_reason_of_a_denial(self):
        self.game.station_answers = [(0, "DockingRequested"), (0, "DockingDenied")]

        result = await self.routine.run()

        self.assertEqual(result, DENIED_RESULT)

    async def test_reports_a_cancelled_request_at_once(self):
        self.game.station_answers = [(0, "DockingRequested"), (0, "DockingCancelled")]

        result = await self.routine.run()

        self.assertEqual(result, RoutineResult("Docking request cancelled"))
        self.assertLess(self.game.seconds_passed, 10)

    async def test_reports_a_timeout_of_the_game_at_once(self):
        self.game.station_answers = [(0, "DockingRequested"), (0, "DockingTimeout")]

        result = await self.routine.run()

        self.assertEqual(result, RoutineResult("Docking request timed out"))
        self.assertLess(self.game.seconds_passed, 10)

    async def test_presses_no_more_keys_when_pilot_closes_the_left_panel(self):
        self.game.key_that_closes_the_panel = RoutineAction.UI_LEFT

        with self.assertRaisesRegex(RuntimeError, "Left panel was closed"):
            await self.routine.run()

        self.assertEqual(self.game.pressed_keys, [RoutineAction.UI_LEFT])

    async def test_does_not_press_ui_focus_when_panel_closed_while_waiting(self):
        self.game.station_answers = [(0, "DockingRequested"), (4, "DockingGranted")]
        self.game.pilot_closes_panel_after = 3

        result = await self.routine.run()

        self.assertEqual(result, GRANTED_RESULT)
        self.assertEqual(self.game.pressed_keys, REQUEST_KEYS)

    async def test_opens_left_panel_when_it_is_closed(self):
        self.game.screen = GameScreen.COCKPIT
        self.game.station_answers = [(0, "DockingDenied")]

        await self.routine.run()

        self.assertEqual(
            self.game.pressed_keys,
            [RoutineAction.FOCUS_LEFT_PANEL, *REQUEST_KEYS, EdAction.UI_FOCUS],
        )

    async def test_raises_when_left_panel_does_not_open(self):
        self.game.screen = GameScreen.COCKPIT
        self.game.focus_key_opens_left_panel = False

        with self.assertRaisesRegex(RuntimeError, "Failed to focus left panel"):
            await self.routine.run()

        self.assertEqual(self.game.pressed_keys, [RoutineAction.FOCUS_LEFT_PANEL])

    async def test_second_run_does_not_see_the_answer_of_the_first(self):
        self.game.station_answers = [(0, "DockingRequested"), (0, "DockingGranted")]
        await self.routine.run()

        second_result = await self.routine.run()

        self.assertEqual(
            second_result, RoutineResult("No station answered the docking request.")
        )


class TestRequestDockingRoutineStartConditions(unittest.TestCase):
    def setUp(self):
        self.keybinds_service = Mock(spec=KeybindsProtocol)
        self.keybinds_service.is_bound.return_value = True
        self.game_state_service = Mock(spec=GameStateProtocol)
        self.routine = RequestDockingRoutine(
            keybinds_service=self.keybinds_service,
            game_state_service=self.game_state_service,
        )
        self.set_game_stats()

    def set_game_stats(
        self,
        screen=GameScreen.COCKPIT,
        is_docked=False,
        is_landed=False,
        is_in_supercruise=False,
        is_in_fsd_jump=False,
    ):
        self.game_state_service.get_game_stats.return_value = make_game_stats_snapshot(
            player=make_player_stats(screen=screen),
            navigation=make_navigation_stats(
                is_docked=is_docked,
                is_in_supercruise=is_in_supercruise,
                is_in_fsd_jump=is_in_fsd_jump,
            ),
            ship=make_ship_stats(is_landed=is_landed),
        )

    def test_can_start_from_the_cockpit_and_every_panel(self):
        for screen in (
            GameScreen.COCKPIT,
            GameScreen.LEFT_PANEL,
            GameScreen.RIGHT_PANEL,
            GameScreen.COMMS_PANEL,
            GameScreen.ROLE_PANEL,
        ):
            with self.subTest(screen=screen):
                self.set_game_stats(screen=screen)

                self.assertIsNone(self.routine.get_reason_it_cannot_start())

    def test_gives_a_reason_for_every_blocking_ship_state(self):
        blocking_states = {
            "docked": dict(is_docked=True),
            "landed": dict(is_landed=True),
            "in supercruise": dict(is_in_supercruise=True),
            "in a hyperspace jump": dict(is_in_fsd_jump=True),
        }
        for state_name, state in blocking_states.items():
            with self.subTest(state=state_name):
                self.set_game_stats(**state)

                self.assertEqual(
                    self.routine.get_reason_it_cannot_start(),
                    f"Docking request unavailable: the ship is {state_name}.",
                )

    def test_gives_a_reason_for_a_screen_that_is_not_a_panel(self):
        for screen in (
            GameScreen.GALAXY_MAP,
            GameScreen.STATION_SERVICES,
            GameScreen.UNKNOWN,
        ):
            with self.subTest(screen=screen):
                self.set_game_stats(screen=screen)

                self.assertEqual(
                    self.routine.get_reason_it_cannot_start(),
                    f"Docking request unavailable: the screen is {screen.value}.",
                )

    def test_gives_a_reason_for_every_unbound_key(self):
        for unbound_key in (
            "FocusLeftPanel",
            "CyclePreviousPanel",
            "UI_Left",
            "UI_Right",
            "UI_Select",
            "UIFocus",
        ):
            with self.subTest(key=unbound_key):
                self.keybinds_service.is_bound.side_effect = lambda action: (
                    action != unbound_key
                )

                self.assertEqual(
                    self.routine.get_reason_it_cannot_start(),
                    f"{unbound_key} is not bound to a keyboard key.",
                )
