import asyncio
import time

from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.protocols.keybinds_protocol import KeybindsProtocol
from edceleste.services.models.game_events import GameScreen
from edceleste.services.models.keybinds_model import (
    RoutineAction,
    action_in_plain_words,
)
from edceleste.services.models.routine_result import RoutineResult

KEYS_OF_THE_ROUTE_ROUTINE = [
    RoutineAction.GALAXY_MAP_OPEN,
    RoutineAction.CAM_ZOOM_IN,
    RoutineAction.CAM_ZOOM_OUT,
    RoutineAction.UI_UP,
    RoutineAction.UI_RIGHT,
    RoutineAction.UI_SELECT,
]

SCREENS_THE_ROUTE_ROUTINE_CAN_START_FROM = [
    GameScreen.COCKPIT,
    GameScreen.LEFT_PANEL,
    GameScreen.RIGHT_PANEL,
    GameScreen.COMMS_PANEL,
    GameScreen.ROLE_PANEL,
]

# Time limits and pauses, to be tuned in the game. Status.json is written about
# once a second.
SECONDS_TO_WAIT_FOR_THE_GALAXY_MAP = 10
SECONDS_TO_WAIT_FOR_THE_ROUTE = 10
SECONDS_FOR_THE_GALAXY_MAP_TO_LOAD = 1.0
SECONDS_FOR_THE_SEARCH_RESULT = 1.0
SECONDS_FOR_THE_CAMERA_TO_REACH_THE_SYSTEM = 2.0
SECONDS_TO_HOLD_SELECT_TO_PLOT = 1.0


def is_same_system_name(first_name: str, second_name: str) -> bool:
    """True when the two names are equal once upper case and every space, also
    inside the name, are ignored."""
    return "".join(first_name.split()).casefold() == (
        "".join(second_name.split()).casefold()
    )


class PlotRouteRoutine:
    _current_run: asyncio.Task | None = None

    def __init__(
        self, keybinds_service: KeybindsProtocol, game_state_service: GameStateProtocol
    ) -> None:
        self._keybinds_service = keybinds_service
        self._game_state_service = game_state_service

    def get_reason_it_cannot_start(self) -> str | None:
        """Checks the keybindings and the latest game stats, presses nothing.
        In this order: a key of the routine has no keyboard binding, the ship is
        in a hyperspace jump, the screen is not the cockpit or a panel (also
        while the screen is still unknown), a menu key also moves the galaxy map
        camera. Returns one sentence for the pilot, or None when the routine can
        start. Raises KeyError when the keybindings are not loaded."""
        for key in KEYS_OF_THE_ROUTE_ROUTINE:
            if not self._keybinds_service.is_bound(key):
                return f"{key.value} is not bound to a keyboard key."

        game_stats = self._game_state_service.get_game_stats()
        if game_stats.navigation.is_in_fsd_jump:
            return "Route plotting unavailable: the ship is in a hyperspace jump."

        screen = game_stats.player.screen
        if screen not in SCREENS_THE_ROUTE_ROUTINE_CAN_START_FROM:
            return f"Route plotting unavailable: the screen is {screen.value}."

        clash = self._keybinds_service.find_menu_key_that_also_moves_the_galaxy_camera()
        if clash is not None:
            menu_action, camera_action = clash
            return (
                "Route plotting unavailable: "
                f"'{action_in_plain_words(menu_action)}' and "
                f"'{action_in_plain_words(camera_action)}' use the same key. "
                "Change one of them in the game's control settings."
            )

        return None

    async def run(self, arguments: dict[str, str] | None = None) -> RoutineResult:
        """Takes the destination from arguments["system_name"] and runs
        plot_route_to_system() as one task, so stop() can cancel it, and returns its
        result. Does not check the start conditions, RoutineRunner does.
        Raises RuntimeError when the name is missing or only spaces (nothing is
        pressed), or the galaxy map cannot be opened or is closed before a key press,
        GameWindowNotFoundException when the game window is gone and KeyError when
        the keybindings are not loaded. After stop(), or when the caller is
        cancelled, it raises asyncio.CancelledError and there is no result."""
        system_name = (arguments or {}).get("system_name", "").strip()
        if not system_name:
            raise RuntimeError(
                'PlotRoute needs arguments {"system_name": "..."}, no route is plotted.'
            )

        self._current_run = asyncio.create_task(self.plot_route_to_system(system_name))
        try:
            return await self._current_run
        finally:
            self._current_run = None

    def stop(self) -> None:
        """Cancels the running routine, so no more keys are pressed. A key held
        right now is let go and the galaxy map is left open. A name that is being
        typed is typed to its end, the Enter after it is not sent. Does nothing
        when the routine is not running."""
        if self._current_run is not None and not self._current_run.done():
            self._current_run.cancel()

    async def plot_route_to_system(self, system_name: str) -> RoutineResult:
        """Presses nothing when the ship is already in that system or the route to it
        is already set, the result says which. Otherwise:
        1. opens the galaxy map,
        2. searches the system and holds select to plot,
        3. waits for the route from the game,
        4. closes the map.
        The result says the number of jumps, or that the route was not plotted, which
        is a normal result and not an error. An error of a step (RuntimeError for the
        map, GameWindowNotFoundException, KeyError) goes through, then the map is not
        closed by this method."""
        navigation = self._game_state_service.get_game_stats().navigation
        if is_same_system_name(navigation.current_star_system, system_name):
            return RoutineResult(
                f"You are already in {navigation.current_star_system}, "
                "no route is plotted."
            )
        if is_same_system_name(navigation.plotted_route_destination, system_name):
            return RoutineResult(
                f"The route to {navigation.plotted_route_destination} is already set, "
                f"jumps left: {navigation.plotted_route_jumps_left}."
            )

        await self.open_galaxy_map()
        await self.type_system_name_and_select_search_result(system_name)
        await self.hold_select_to_plot_route()
        result = await self.wait_for_route_ending_at_system(system_name)
        await self.close_galaxy_map()
        return result

    async def open_galaxy_map(self) -> None:
        """Presses the galaxy map key, which opens a closed map (the routine never
        starts with the map open), and waits up to
        SECONDS_TO_WAIT_FOR_THE_GALAXY_MAP for the game to report the map screen,
        then a moment for the map to load. Raises RuntimeError when the screen does
        not show up in time, GameWindowNotFoundException when the game window is gone
        and KeyError when the keybindings are not loaded."""
        await self._keybinds_service.press_keys_for_action_or_routine(
            RoutineAction.GALAXY_MAP_OPEN, hold_seconds=0.2
        )
        wait_started_at = time.time()
        while not self.is_galaxy_map_open():
            if time.time() - wait_started_at >= SECONDS_TO_WAIT_FOR_THE_GALAXY_MAP:
                raise RuntimeError("Failed to open the galaxy map")
            await asyncio.sleep(0.5)
        await asyncio.sleep(SECONDS_FOR_THE_GALAXY_MAP_TO_LOAD)

    async def type_system_name_and_select_search_result(self, system_name: str) -> None:
        """In the open galaxy map, one after another:
        1. zoom in, UI up, UI select: puts the cursor into the search field,
        2. types the name, then types a newline, which the game takes as Enter,
        3. waits for the search, then UI right and UI select: picks the result,
        4. zooms out.
        Nothing tells whether the search found anything, the keys are pressed either
        way. Raises RuntimeError when the map is closed before a key press or the
        typing, GameWindowNotFoundException when the game window is gone."""
        await self.press_key_in_galaxy_map(RoutineAction.CAM_ZOOM_IN)
        await self.press_key_in_galaxy_map(RoutineAction.UI_UP)
        await self.press_key_in_galaxy_map(RoutineAction.UI_SELECT)
        await self.type_in_galaxy_map(system_name)
        await self.type_in_galaxy_map("\n")
        await asyncio.sleep(SECONDS_FOR_THE_SEARCH_RESULT)
        await self.press_key_in_galaxy_map(RoutineAction.UI_RIGHT)
        await self.press_key_in_galaxy_map(RoutineAction.UI_SELECT)
        await self.press_key_in_galaxy_map(RoutineAction.CAM_ZOOM_OUT)

    async def hold_select_to_plot_route(self) -> None:
        """Waits for the camera to reach the found system, then holds select,
        which plots the route. Raises RuntimeError when the map is closed."""
        await asyncio.sleep(SECONDS_FOR_THE_CAMERA_TO_REACH_THE_SYSTEM)
        await self.press_key_in_galaxy_map(
            RoutineAction.UI_SELECT, hold_seconds=SECONDS_TO_HOLD_SELECT_TO_PLOT
        )

    async def wait_for_route_ending_at_system(self, system_name: str) -> RoutineResult:
        """Reads the game stats every 0.5 s, up to SECONDS_TO_WAIT_FOR_THE_ROUTE,
        until the last system of the plotted route has that name (compared with
        is_same_system_name). Returns the number of jumps. When the time is up (no
        route, or a route to another system) returns "was not plotted", a normal
        result and not an error. Presses nothing."""
        wait_started_at = time.time()
        while time.time() - wait_started_at < SECONDS_TO_WAIT_FOR_THE_ROUTE:
            navigation = self._game_state_service.get_game_stats().navigation
            if is_same_system_name(navigation.plotted_route_destination, system_name):
                return RoutineResult(
                    f"Route to {navigation.plotted_route_destination} plotted, "
                    f"jumps: {navigation.plotted_route_jumps_left}."
                )
            await asyncio.sleep(0.5)

        return RoutineResult(f"Route to {system_name} was not plotted.")

    async def close_galaxy_map(self) -> None:
        """Presses the galaxy map key again, only when the latest screen is still the
        map. The screen can be a second old, so a map the pilot has just closed could
        be opened again. Does not wait for the map to close. Raises
        GameWindowNotFoundException when the game window is gone."""
        if not self.is_galaxy_map_open():
            return
        await self._keybinds_service.press_keys_for_action_or_routine(
            RoutineAction.GALAXY_MAP_OPEN, hold_seconds=0.2
        )

    async def press_key_in_galaxy_map(
        self, action: RoutineAction, hold_seconds: float = 0.2
    ) -> None:
        """Holds the key only when the galaxy map is still open, then waits 0.5 s
        for the game to react. Otherwise presses nothing and raises
        RuntimeError."""
        self.raise_if_galaxy_map_is_closed()
        await self._keybinds_service.press_keys_for_action_or_routine(
            action, hold_seconds=hold_seconds
        )
        await asyncio.sleep(0.5)

    async def type_in_galaxy_map(self, text: str) -> None:
        """Types the text only when the galaxy map is still open. Otherwise types
        nothing and raises RuntimeError."""
        self.raise_if_galaxy_map_is_closed()
        await self._keybinds_service.type_text_into_game(text)

    def raise_if_galaxy_map_is_closed(self) -> None:
        """Raises RuntimeError when the latest screen is not the galaxy map. The
        screen comes from Status.json, so it can lag about a second."""
        if not self.is_galaxy_map_open():
            raise RuntimeError("Galaxy map was closed, route routine stopped")

    def is_galaxy_map_open(self) -> bool:
        """False for any other screen, also while the screen is still unknown. The
        screen comes from Status.json, so it can lag about a second."""
        screen = self._game_state_service.get_game_stats().player.screen
        return screen == GameScreen.GALAXY_MAP
