import asyncio
import unittest
from unittest.mock import Mock, patch

from edceleste.adapters.tools.routines.plot_route_routine import PlotRouteRoutine
from edceleste.services.models.game_events import GameScreen
from edceleste.services.models.keybinds_model import (
    GalaxyCameraAction,
    RoutineAction,
)
from edceleste.services.models.routine_result import RoutineResult
from tests.use_cases.dashboard.game_stats_fixtures import (
    make_game_stats_snapshot,
    make_navigation_stats,
    make_player_stats,
    make_ship_stats,
)

ROUTINE_MODULE = "edceleste.adapters.tools.routines.plot_route_routine"

ASK_FOR_COLONIA = {"system_name": "Colonia"}

KEYS_UP_TO_THE_SEARCH_FIELD = [
    RoutineAction.GALAXY_MAP_OPEN,
    RoutineAction.CAM_ZOOM_IN,
    RoutineAction.UI_UP,
    RoutineAction.UI_SELECT,
]
KEYS_AFTER_THE_SEARCH = [
    RoutineAction.UI_RIGHT,
    RoutineAction.UI_SELECT,
    RoutineAction.CAM_ZOOM_OUT,
    # held to plot the route
    RoutineAction.UI_SELECT,
]


class FakeGame:
    """Plays the key presser and the game state. Keys and typed texts go into one
    list, so their order is checked too. Time only moves when the routine
    sleeps."""

    def __init__(self):
        self.screen = GameScreen.COCKPIT
        self.current_star_system = "Sol"
        self.destination = ""
        self.jumps = 0
        self.is_in_fsd_jump = False
        # What the game sets when select is held, "" = the search found nothing
        self.system_the_game_plots_to = "Colonia"
        self.map_key_opens_the_map = True
        self.key_that_closes_the_map = None
        self.typing_never_ends = False
        self.unbound_keys = []
        self.camera_clash = None
        self.pressed_keys = []
        self.held_seconds = []
        self.seconds_passed = 0.0
        self._real_sleep = asyncio.sleep

    def get_game_stats(self):
        return make_game_stats_snapshot(
            player=make_player_stats(screen=self.screen),
            navigation=make_navigation_stats(
                current_star_system=self.current_star_system,
                plotted_route_destination=self.destination,
                plotted_route_jumps_left=self.jumps,
                is_in_fsd_jump=self.is_in_fsd_jump,
            ),
            ship=make_ship_stats(),
        )

    def is_bound(self, action):
        return action not in self.unbound_keys

    def find_menu_key_that_also_moves_the_galaxy_camera(self):
        return self.camera_clash

    async def press_keys_for_action_or_routine(self, action, hold_seconds=0.0):
        self.pressed_keys.append(action)
        self.held_seconds.append(hold_seconds)

        if action == RoutineAction.GALAXY_MAP_OPEN:
            if self.screen == GameScreen.GALAXY_MAP:
                self.screen = GameScreen.COCKPIT
            elif self.map_key_opens_the_map:
                self.screen = GameScreen.GALAXY_MAP
        if action == self.key_that_closes_the_map:
            self.screen = GameScreen.COCKPIT
        if action == RoutineAction.UI_SELECT and hold_seconds == 1.0:
            if self.system_the_game_plots_to:
                self.destination = self.system_the_game_plots_to
                self.jumps = 3

    async def type_text_into_game(self, text):
        self.pressed_keys.append(text)
        if self.typing_never_ends:
            await asyncio.Event().wait()

    async def sleep(self, seconds):
        self.seconds_passed += seconds
        await self._real_sleep(0)


class TestPlotRouteRoutine(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.game = FakeGame()
        self.routine = PlotRouteRoutine(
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

    async def test_plots_the_route_and_reports_the_jumps(self):
        result = await self.routine.run(ASK_FOR_COLONIA)

        self.assertEqual(result, RoutineResult("Route to Colonia plotted, jumps: 3."))
        self.assertEqual(
            self.game.pressed_keys,
            [
                *KEYS_UP_TO_THE_SEARCH_FIELD,
                "Colonia",
                "\n",
                *KEYS_AFTER_THE_SEARCH,
                RoutineAction.GALAXY_MAP_OPEN,
            ],
        )
        self.assertEqual(self.game.screen, GameScreen.COCKPIT)

    async def test_says_the_route_was_not_plotted_and_closes_the_map(self):
        self.game.system_the_game_plots_to = ""

        result = await self.routine.run(ASK_FOR_COLONIA)

        self.assertEqual(result, RoutineResult("Route to Colonia was not plotted."))
        self.assertEqual(self.game.pressed_keys[-1], RoutineAction.GALAXY_MAP_OPEN)
        self.assertEqual(self.game.screen, GameScreen.COCKPIT)

    async def test_presses_nothing_when_already_in_the_system(self):
        self.game.current_star_system = "Alpha Centauri"

        result = await self.routine.run({"system_name": " alphacentauri "})

        self.assertEqual(
            result,
            RoutineResult("You are already in Alpha Centauri, no route is plotted."),
        )
        self.assertEqual(self.game.pressed_keys, [])

    async def test_presses_nothing_when_the_route_is_already_set(self):
        self.game.destination = "Colonia"
        self.game.jumps = 7

        result = await self.routine.run({"system_name": "colonia"})

        self.assertEqual(
            result,
            RoutineResult("The route to Colonia is already set, jumps left: 7."),
        )
        self.assertEqual(self.game.pressed_keys, [])

    async def test_stops_when_the_galaxy_map_is_closed_midway(self):
        self.game.key_that_closes_the_map = RoutineAction.UI_UP

        with self.assertRaisesRegex(RuntimeError, "Galaxy map was closed"):
            await self.routine.run(ASK_FOR_COLONIA)

        self.assertEqual(
            self.game.pressed_keys,
            [
                RoutineAction.GALAXY_MAP_OPEN,
                RoutineAction.CAM_ZOOM_IN,
                RoutineAction.UI_UP,
            ],
        )

    async def test_fails_when_the_galaxy_map_does_not_open(self):
        self.game.map_key_opens_the_map = False

        with self.assertRaisesRegex(RuntimeError, "Failed to open the galaxy map"):
            await self.routine.run(ASK_FOR_COLONIA)

        self.assertEqual(self.game.pressed_keys, [RoutineAction.GALAXY_MAP_OPEN])

    async def test_presses_nothing_without_a_system_name(self):
        for arguments in [None, {}, {"system_name": "  "}, {"system": "Colonia"}]:
            with self.subTest(arguments=arguments):
                with self.assertRaisesRegex(RuntimeError, "system_name"):
                    await self.routine.run(arguments)

                self.assertEqual(self.game.pressed_keys, [])

    async def test_does_not_send_enter_when_stopped_while_typing(self):
        self.game.typing_never_ends = True
        run = asyncio.create_task(self.routine.run(ASK_FOR_COLONIA))
        for _ in range(100):
            await self.game._real_sleep(0)

        self.routine.stop()

        with self.assertRaises(asyncio.CancelledError):
            await run
        self.assertEqual(
            self.game.pressed_keys, [*KEYS_UP_TO_THE_SEARCH_FIELD, "Colonia"]
        )

    async def test_cannot_start_with_an_unbound_key_in_a_jump_or_on_a_wrong_screen(
        self,
    ):
        cases = {
            "CamZoomIn is not bound to a keyboard key.": {
                "unbound_keys": [RoutineAction.CAM_ZOOM_IN]
            },
            "Route plotting unavailable: the ship is in a hyperspace jump.": {
                "is_in_fsd_jump": True
            },
            "Route plotting unavailable: the screen is galaxy map.": {
                "screen": GameScreen.GALAXY_MAP
            },
            "Route plotting unavailable: the screen is unknown.": {
                "screen": GameScreen.UNKNOWN
            },
        }
        for reason, game_values in cases.items():
            with self.subTest(reason=reason):
                game = FakeGame()
                for name, value in game_values.items():
                    setattr(game, name, value)
                routine = PlotRouteRoutine(
                    keybinds_service=game, game_state_service=game
                )

                self.assertEqual(routine.get_reason_it_cannot_start(), reason)

    async def test_cannot_start_when_a_menu_key_moves_the_camera(self):
        self.assertIsNone(self.routine.get_reason_it_cannot_start())
        self.game.camera_clash = (
            RoutineAction.UI_UP,
            GalaxyCameraAction.CAM_TRANSLATE_FORWARD,
        )

        self.assertEqual(
            self.routine.get_reason_it_cannot_start(),
            "Route plotting unavailable: 'UI up' and 'Cam translate forward' use "
            "the same key. Change one of them in the game's control settings.",
        )


if __name__ == "__main__":
    unittest.main()
