import unittest
from unittest.mock import AsyncMock, Mock

from pydantic_ai import Tool

from edceleste.adapters.tools.perform_game_action import PerformGameAction
from edceleste.adapters.tools.tool_register import ToolRegister
from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.services.exceptions.game_window_exception import (
    GameWindowNotFoundException,
)
from edceleste.services.keybinds_service import KeybindService
from edceleste.services.models.game_stats import GameStatsSnapshot
from edceleste.services.models.keybinds_model import EdAction
from edceleste.services.models.reply_text import REPLY_TEXTS
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.models.routine_result import RoutineResult
from edceleste.services.models.settings_model import GameActionsModel, SettingsModel
from edceleste.services.routine_runner import (
    RoutineException,
    RoutineRunner,
    RoutineStoppedByPilotException,
)
from edceleste.services.settings_service import SettingsService
from tests.use_cases.dashboard.game_stats_fixtures import (
    make_game_stats_snapshot,
    make_navigation_stats,
    make_ship_stats,
)


def make_stats(
    is_docked=False, is_landed=False, is_in_supercruise=False, is_in_fsd_jump=False
) -> GameStatsSnapshot:
    """A snapshot where only the four states that block actions can be set."""
    return make_game_stats_snapshot(
        navigation=make_navigation_stats(
            is_docked=is_docked,
            is_in_supercruise=is_in_supercruise,
            is_in_fsd_jump=is_in_fsd_jump,
        ),
        ship=make_ship_stats(is_landed=is_landed),
    )


# The name of a blocking state (as the reason sentence says it) and how to set it
BLOCKING_STATES = {
    "docked": dict(is_docked=True),
    "landed": dict(is_landed=True),
    "in supercruise": dict(is_in_supercruise=True),
    "in a hyperspace jump": dict(is_in_fsd_jump=True),
}


class TestPerformGameAction(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # pydantic_ai validates the arguments against the signature, so the tool
        # is called with a real EdAction instead of a raw dict.
        self.keybind_service = Mock(spec=KeybindService)
        self.keybind_service.press_keys_for_action_or_routine = AsyncMock()
        self.keybind_service.is_bound.return_value = True
        self.settings_service = Mock(spec=SettingsService)
        self.settings_service.get_settings.return_value = Mock(
            spec=SettingsModel,
            game_actions=GameActionsModel(enabled=True),
        )
        self.game_state_protocol = Mock(spec=GameStateProtocol)
        self.game_state_protocol.get_game_stats.return_value = make_stats()
        self.tool = PerformGameAction(
            keybind_service=self.keybind_service,
            settings_service=self.settings_service,
            game_state_protocol=self.game_state_protocol,
            routine_runner=Mock(spec=RoutineRunner),
        )

    async def test_should_press_keys_for_known_action_value(self):
        result = await self.tool.perform_game_action(EdAction.TOGGLE_FLIGHT_ASSIST)

        self.keybind_service.press_keys_for_action_or_routine.assert_awaited_once_with(
            EdAction.TOGGLE_FLIGHT_ASSIST
        )
        self.assertFalse(result.metadata["is_error"])
        self.assertEqual(
            result.return_value,
            "Performed game action: ToggleFlightAssist",
        )

    async def test_should_return_error_when_game_actions_are_disabled(self):
        self.settings_service.get_settings.return_value = Mock(
            spec=SettingsModel,
            game_actions=GameActionsModel(enabled=False),
        )

        result = await self.tool.perform_game_action(EdAction.TOGGLE_FLIGHT_ASSIST)

        self.keybind_service.press_keys_for_action_or_routine.assert_not_awaited()
        self.assertTrue(result.metadata["is_error"])
        self.assertEqual(
            result.return_value,
            "Game actions are disabled by the user.",
        )

    async def test_should_return_error_when_action_has_no_keyboard_key(self):
        self.keybind_service.is_bound.return_value = False

        result = await self.tool.perform_game_action(EdAction.USE_SHIELD_CELL)

        self.keybind_service.is_bound.assert_called_once_with(EdAction.USE_SHIELD_CELL)
        self.keybind_service.press_keys_for_action_or_routine.assert_not_awaited()
        self.assertTrue(result.metadata["is_error"])
        self.assertEqual(
            result.return_value,
            "UseShieldCell is not bound to a keyboard key.",
        )

    async def test_should_return_error_when_keybinds_are_not_loaded(self):
        self.keybind_service.is_bound.side_effect = KeyError(EdAction.USE_SHIELD_CELL)

        result = await self.tool.perform_game_action(EdAction.USE_SHIELD_CELL)

        self.keybind_service.press_keys_for_action_or_routine.assert_not_awaited()
        self.assertTrue(result.metadata["is_error"])
        self.assertEqual(
            result.return_value,
            "Game actions are not available: the keybindings are not loaded.",
        )

    async def test_should_return_error_when_game_window_not_found(self):
        self.keybind_service.press_keys_for_action_or_routine.side_effect = (
            GameWindowNotFoundException()
        )

        result = await self.tool.perform_game_action(EdAction.LANDING_GEAR_TOGGLE)

        self.assertTrue(result.metadata["is_error"])
        self.assertEqual(
            result.return_value,
            "Game window not found, nothing was pressed.",
        )


class TestPerformGameActionAvailability(unittest.IsolatedAsyncioTestCase):
    """What the ship cannot do right now: nothing is pressed and the tool says
    why, as a normal answer (unavailable), not as an error."""

    def setUp(self):
        self.keybind_service = Mock(spec=KeybindService)
        self.keybind_service.press_keys_for_action_or_routine = AsyncMock()
        self.keybind_service.is_bound.return_value = True
        self.settings_service = Mock(spec=SettingsService)
        self.settings_service.get_settings.return_value = Mock(
            spec=SettingsModel,
            game_actions=GameActionsModel(enabled=True),
        )
        self.game_state_protocol = Mock(spec=GameStateProtocol)
        self.game_state_protocol.get_game_stats.return_value = make_stats()
        self.tool = PerformGameAction(
            keybind_service=self.keybind_service,
            settings_service=self.settings_service,
            game_state_protocol=self.game_state_protocol,
            routine_runner=Mock(spec=RoutineRunner),
        )

    async def assert_refused_in_each_state(
        self, action: EdAction, action_name: str, state_names: list[str]
    ):
        """Puts the ship in each of the states one by one and checks that the
        tool refuses with the sentence for that state and presses nothing."""
        for state_name in state_names:
            with self.subTest(state=state_name):
                self.game_state_protocol.get_game_stats.return_value = make_stats(
                    **BLOCKING_STATES[state_name]
                )

                result = await self.tool.perform_game_action(action)

                self.assertEqual(
                    result.return_value,
                    f"{action_name} unavailable: the ship is {state_name}.",
                )
                self.assertEqual(
                    result.metadata, {"is_error": False, "unavailable": True}
                )
                self.keybind_service.press_keys_for_action_or_routine.assert_not_awaited()

    async def test_should_have_a_prepared_reply_for_every_refusal(self):
        # Instinct says the part before the colon, so it must be a clip text
        for action in (
            EdAction.LANDING_GEAR_TOGGLE,
            EdAction.TOGGLE_CARGO_SCOOP,
            EdAction.DEPLOY_HARDPOINT_TOGGLE,
        ):
            with self.subTest(action=action):
                self.game_state_protocol.get_game_stats.return_value = make_stats(
                    is_docked=True
                )

                result = await self.tool.perform_game_action(action)

                self.assertIn(str(result.return_value).split(":")[0], REPLY_TEXTS)

    async def test_should_refuse_the_landing_gear_in_every_blocking_state(self):
        await self.assert_refused_in_each_state(
            EdAction.LANDING_GEAR_TOGGLE,
            "Landing gear",
            ["docked", "landed", "in supercruise", "in a hyperspace jump"],
        )

    async def test_should_refuse_the_cargo_scoop_in_every_blocking_state(self):
        await self.assert_refused_in_each_state(
            EdAction.TOGGLE_CARGO_SCOOP,
            "Cargo scoop",
            ["docked", "landed", "in supercruise", "in a hyperspace jump"],
        )

    async def test_should_refuse_the_hardpoints_when_docked_landed_or_in_a_hyperspace_jump(  # noqa: E501
        self,
    ):
        await self.assert_refused_in_each_state(
            EdAction.DEPLOY_HARDPOINT_TOGGLE,
            "Hardpoints",
            ["docked", "landed", "in a hyperspace jump"],
        )

    async def test_should_deploy_the_hardpoints_in_supercruise(self):
        self.game_state_protocol.get_game_stats.return_value = make_stats(
            is_in_supercruise=True
        )

        result = await self.tool.perform_game_action(EdAction.DEPLOY_HARDPOINT_TOGGLE)

        self.keybind_service.press_keys_for_action_or_routine.assert_awaited_once_with(
            EdAction.DEPLOY_HARDPOINT_TOGGLE
        )
        self.assertEqual(result.metadata, {"is_error": False})

    async def test_should_press_the_landing_gear_when_no_blocking_state_is_true(self):
        result = await self.tool.perform_game_action(EdAction.LANDING_GEAR_TOGGLE)

        self.keybind_service.press_keys_for_action_or_routine.assert_awaited_once_with(
            EdAction.LANDING_GEAR_TOGGLE
        )
        self.assertEqual(result.metadata, {"is_error": False})
        self.assertEqual(
            result.return_value, "Performed game action: LandingGearToggle"
        )

    async def test_should_press_an_action_that_has_no_row_whatever_the_state(self):
        self.game_state_protocol.get_game_stats.return_value = make_stats(
            is_docked=True,
            is_landed=True,
            is_in_supercruise=True,
            is_in_fsd_jump=True,
        )

        result = await self.tool.perform_game_action(EdAction.SET_SPEED_ZERO)

        self.keybind_service.press_keys_for_action_or_routine.assert_awaited_once_with(
            EdAction.SET_SPEED_ZERO
        )
        self.assertEqual(result.metadata, {"is_error": False})

    async def test_should_name_the_first_true_state_when_several_are_true(self):
        self.game_state_protocol.get_game_stats.return_value = make_stats(
            is_docked=True, is_landed=True
        )

        result = await self.tool.perform_game_action(EdAction.LANDING_GEAR_TOGGLE)

        self.assertEqual(
            result.return_value, "Landing gear unavailable: the ship is docked."
        )

    async def test_should_report_disabled_game_actions_before_the_ship_state(self):
        self.settings_service.get_settings.return_value = Mock(
            spec=SettingsModel,
            game_actions=GameActionsModel(enabled=False),
        )
        self.game_state_protocol.get_game_stats.return_value = make_stats(
            is_docked=True
        )

        result = await self.tool.perform_game_action(EdAction.LANDING_GEAR_TOGGLE)

        self.assertEqual(result.return_value, "Game actions are disabled by the user.")
        self.assertEqual(result.metadata, {"is_error": True})

    async def test_should_ask_the_game_state_on_every_call(self):
        self.game_state_protocol.get_game_stats.side_effect = [
            make_stats(is_docked=True),
            make_stats(),
        ]

        first_result = await self.tool.perform_game_action(EdAction.LANDING_GEAR_TOGGLE)
        second_result = await self.tool.perform_game_action(
            EdAction.LANDING_GEAR_TOGGLE
        )

        self.assertTrue(first_result.metadata["unavailable"])
        self.assertEqual(second_result.metadata, {"is_error": False})
        self.assertEqual(self.game_state_protocol.get_game_stats.call_count, 2)
        self.keybind_service.press_keys_for_action_or_routine.assert_awaited_once_with(
            EdAction.LANDING_GEAR_TOGGLE
        )


class TestPerformGameActionRoutines(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.keybind_service = Mock(spec=KeybindService)
        self.settings_service = Mock(spec=SettingsService)
        self.set_game_actions(enabled=True)
        self.routine_runner = Mock(spec=RoutineRunner)
        self.routine_runner.run_routine = AsyncMock(
            return_value=RoutineResult("Docking granted")
        )
        self.tool = PerformGameAction(
            keybind_service=self.keybind_service,
            settings_service=self.settings_service,
            game_state_protocol=Mock(spec=GameStateProtocol),
            routine_runner=self.routine_runner,
        )

    def set_game_actions(self, enabled: bool):
        self.settings_service.get_settings.return_value = Mock(
            spec=SettingsModel,
            game_actions=GameActionsModel(enabled=enabled),
        )

    async def request_docking(self):
        return await self.tool.perform_game_action(RoutineName.REQUEST_DOCKING)

    async def test_should_run_a_routine_through_the_runner(self):
        result = await self.request_docking()

        self.routine_runner.run_routine.assert_awaited_once_with(
            RoutineName.REQUEST_DOCKING, None
        )
        self.keybind_service.press_keys_for_action_or_routine.assert_not_called()
        self.assertEqual(result.return_value, "Docking granted")
        self.assertEqual(
            result.metadata, {"is_error": False, "ship_already_says_it": False}
        )

    async def test_passes_the_arguments_to_the_routine(self):
        await self.tool.perform_game_action(
            RoutineName.PLOT_ROUTE, {"system_name": "Colonia"}
        )

        self.routine_runner.run_routine.assert_awaited_once_with(
            RoutineName.PLOT_ROUTE, {"system_name": "Colonia"}
        )

    async def test_should_pass_on_that_the_ship_already_says_the_result(self):
        self.routine_runner.run_routine.return_value = RoutineResult(
            "Docking granted", ship_already_says_it=True
        )

        result = await self.request_docking()

        self.assertTrue(result.metadata["ship_already_says_it"])

    async def test_should_not_run_a_routine_when_game_actions_are_disabled(self):
        self.set_game_actions(enabled=False)

        result = await self.request_docking()

        self.routine_runner.run_routine.assert_not_awaited()
        self.assertEqual(result.return_value, "Game actions are disabled by the user.")
        self.assertEqual(result.metadata, {"is_error": True})

    async def test_lets_the_stop_by_the_pilot_through(self):
        self.routine_runner.run_routine.side_effect = RoutineStoppedByPilotException()

        with self.assertRaises(RoutineStoppedByPilotException):
            await self.request_docking()

    async def test_should_return_the_reason_of_a_failed_routine_as_an_error(self):
        failures = {
            RoutineException("The ship is docked."): "The ship is docked.",
            RuntimeError("Left panel was closed"): "Left panel was closed",
            GameWindowNotFoundException(): (
                "Game window not found, the routine was stopped."
            ),
            KeyError("UI_Select"): (
                "Game actions are not available: the keybindings are not loaded."
            ),
        }
        for error, reason in failures.items():
            with self.subTest(error=type(error).__name__):
                self.routine_runner.run_routine.side_effect = error

                result = await self.request_docking()

                self.assertEqual(result.return_value, reason)
                self.assertEqual(result.metadata, {"is_error": True})


class TestPerformGameActionSchema(unittest.TestCase):
    """The tool no longer hand writes a JSON schema, pydantic_ai builds it."""

    def setUp(self):
        self.tool = PerformGameAction(
            keybind_service=Mock(spec=KeybindService),
            settings_service=Mock(spec=SettingsService),
            game_state_protocol=Mock(spec=GameStateProtocol),
            routine_runner=Mock(spec=RoutineRunner),
        )
        registered_tool = ToolRegister(groups=[self.tool]).get_tools()[0]
        self.pydantic_tool = Tool(registered_tool.func, name=registered_tool.name)

    def test_should_take_description_from_the_docstring(self):
        self.assertEqual(
            self.pydantic_tool.description,
            "Perform a game action based on the provided type of action",
        )

    def test_should_require_action_argument(self):
        schema = self.pydantic_tool.function_schema.json_schema

        self.assertEqual(schema["required"], ["action"])

    def test_should_list_every_routine_in_the_schema(self):
        schema = self.pydantic_tool.function_schema.json_schema

        self.assertEqual(
            schema["$defs"]["RoutineName"]["enum"],
            [routine.value for routine in RoutineName],
        )

    def test_tells_the_llm_which_arguments_plot_route_needs(self):
        schema = self.pydantic_tool.function_schema.json_schema

        self.assertIn('{"system_name":', schema["$defs"]["RoutineName"]["description"])

    def test_should_list_every_ed_action_in_the_schema(self):
        schema = self.pydantic_tool.function_schema.json_schema

        self.assertEqual(
            schema["$defs"]["EdAction"]["enum"],
            [action.value for action in EdAction],
        )


if __name__ == "__main__":
    unittest.main()
