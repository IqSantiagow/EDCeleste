from pydantic_ai import ToolReturn

from edceleste.adapters.tools.tool_register import ToolRegister
from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.services.exceptions.game_window_exception import (
    GameWindowNotFoundException,
)
from edceleste.services.keybinds_service import KeybindService
from edceleste.services.models.game_stats import GameStatsSnapshot
from edceleste.services.models.keybinds_model import EdAction
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.routine_runner import RoutineException, RoutineRunner
from edceleste.services.settings_service import SettingsService


class PerformGameAction:
    def __init__(
        self,
        keybind_service: KeybindService,
        settings_service: SettingsService,
        game_state_protocol: GameStateProtocol,
        routine_runner: RoutineRunner,
    ) -> None:
        """Only stores the dependencies. The game_actions switch is read on
        every perform_game_action(), so turning it off works without a reload."""
        self.keybind_service = keybind_service
        self.settings_service = settings_service
        self.game_state_protocol = game_state_protocol
        self.routine_runner = routine_runner

    # pydantic_ai sends the docstring below to the LLM as the tool description,
    # so it is written for the LLM, not for us. How it works: presses the key
    # bound to the action in the game. Four failures come back as a ToolReturn
    # with is_error=True in the metadata, so the LLM can tell the pilot: game
    # actions switched off in the settings, keybindings not loaded (broken or
    # incomplete file), action without a keyboard key, or game window not
    # found (then nothing is pressed). An action the ship
    # cannot do right now (see get_unavailable_reason) comes back with
    # unavailable=True and the reason as the text, nothing is pressed. The
    # LLM tells the pilot the reason in its own words, Instinct says the same
    # text as its reply. Any other error from KeybindService is raised as it is.
    # A RoutineName goes to the RoutineRunner instead (see _run_routine), only
    # the game actions switch is checked before it. arguments is only for
    # routines (which keys a routine needs is in the RoutineName docstring, the
    # LLM reads it from the schema), a key action ignores it.
    @ToolRegister.register_tool(
        name="perform_game_action",
        readable_name="Perform Game Action",
        param_name="action",
    )
    async def perform_game_action(
        self,
        action: EdAction | RoutineName,
        arguments: dict[str, str] | None = None,
    ) -> ToolReturn:
        """Perform a game action based on the provided type of action"""
        if not self.settings_service.get_settings().game_actions.enabled:
            return self._error("Game actions are disabled by the user.")

        if isinstance(action, RoutineName):
            return await self._run_routine(action, arguments)

        try:
            is_bound = self.keybind_service.is_bound(action)
        except KeyError:
            return self._error(
                "Game actions are not available: the keybindings are not loaded."
            )

        if not is_bound:
            return self._error(f"{action.value} is not bound to a keyboard key.")

        unavailable_reason = self.get_unavailable_reason(
            action, self.game_state_protocol.get_game_stats()
        )
        if unavailable_reason is not None:
            return ToolReturn(
                return_value=unavailable_reason,
                metadata={"is_error": False, "unavailable": True},
            )

        try:
            await self.keybind_service.press_keys_for_action_or_routine(action)
        except GameWindowNotFoundException:
            return self._error("Game window not found, nothing was pressed.")

        return ToolReturn(
            return_value=f"Performed game action: {action.value}",
            metadata={"is_error": False},
        )

    async def _run_routine(
        self, name: RoutineName, arguments: dict[str, str] | None
    ) -> ToolReturn:
        """Runs the routine through the RoutineRunner, which presses keys in
        the game and can take half a minute. Returns the message of the routine.
        The metadata "ship_already_says_it" is taken from the routine, when
        True LLMService does not speak the reply of the LLM.
        A routine that is refused or gives up on its own (e.g. the panel was
        closed), a missing game window and keybindings that are not loaded come
        back as an error ToolReturn with the reason.
        A stop by the pilot with push-to-talk is different: there is no
        ToolReturn, RoutineStoppedByPilotException is raised through. It ends
        the turn of the LLM, so nothing is said about the stop."""
        try:
            result = await self.routine_runner.run_routine(name, arguments)
        except KeyError:
            return self._error(
                "Game actions are not available: the keybindings are not loaded."
            )
        except GameWindowNotFoundException:
            return self._error("Game window not found, the routine was stopped.")
        except (RoutineException, RuntimeError) as error:
            return self._error(str(error))

        return ToolReturn(
            return_value=result.message,
            metadata={
                "is_error": False,
                "ship_already_says_it": result.ship_already_says_it,
            },
        )

    def get_unavailable_reason(
        self, action: EdAction, game_stats: GameStatsSnapshot
    ) -> str | None:
        """The table of what the ship cannot do. Decides from game_stats only,
        reads no file, presses nothing and raises nothing.

        The states that block an action come from game_stats and are checked in
        this order: "docked" (navigation.is_docked), "landed" (ship.is_landed),
        "in supercruise" (navigation.is_in_supercruise) and "in a hyperspace
        jump" (navigation.is_in_fsd_jump).
        - Landing gear ("Landing gear") and cargo scoop ("Cargo scoop"): blocked
          by all four states.
        - Hardpoints ("Hardpoints"): blocked by docked, landed and a hyperspace
          jump. In supercruise they are allowed on purpose, as in issue #113.
        - Every other action has no row, so it is always possible.
        A new action that depends on the ship state is a new case in the match
        below.

        Returns None when the action is possible. Otherwise returns one sentence
        for the pilot and the LLM: "<name> unavailable: the ship is <state>.",
        e.g. "Landing gear unavailable: the ship is in supercruise." The first
        state of the order above that is true gives the reason.
        """
        states = {
            "docked": game_stats.navigation.is_docked,
            "landed": game_stats.ship.is_landed,
            "in supercruise": game_stats.navigation.is_in_supercruise,
            "in a hyperspace jump": game_stats.navigation.is_in_fsd_jump,
        }
        match action:
            case EdAction.LANDING_GEAR_TOGGLE:
                action_name = "Landing gear"
                blocking_states = [
                    "docked",
                    "landed",
                    "in supercruise",
                    "in a hyperspace jump",
                ]
            case EdAction.TOGGLE_CARGO_SCOOP:
                action_name = "Cargo scoop"
                blocking_states = [
                    "docked",
                    "landed",
                    "in supercruise",
                    "in a hyperspace jump",
                ]
            case EdAction.DEPLOY_HARDPOINT_TOGGLE:
                action_name = "Hardpoints"
                blocking_states = ["docked", "landed", "in a hyperspace jump"]
            case _:
                return None

        for state_name in blocking_states:
            if states[state_name]:
                return f"{action_name} unavailable: the ship is {state_name}."

        return None

    @staticmethod
    def _error(message: str) -> ToolReturn:
        """Builds the ToolReturn for a refused or failed action. The message goes
        to the LLM as the return value and metadata "is_error" is True, which
        LLMService reads to show the result as an error. Nothing is pressed."""
        return ToolReturn(
            return_value=message,
            metadata={"is_error": True},
        )
