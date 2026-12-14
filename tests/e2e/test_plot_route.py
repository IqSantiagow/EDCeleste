import re
import time
from pathlib import Path

import allure
import pytest
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall

from tests.e2e.conftest import send_comms_message
from tests.e2e.test_game_state_prompt import game_state_of_llm
from tests.e2e.test_request_docking import (
    COCKPIT,
    SELECT,
    game_reports_the_ship,
    wait_for_celestes_answer_in_comms,
    wait_until_celeste_says,
)
from tests.e2e.test_route_cargo_modules_in_game_state import (
    ROUTE_SYSTEMS,
    write_route_file,
)
from tests.e2e.test_startup_loading import fuel_in_the_hud

pytestmark = [pytest.mark.anyio, allure.feature("Plotting a route on one command")]

# The numbers the game writes as GuiFocus to Status.json
GALAXY_MAP = 6
SYSTEM_MAP = 7

# The bit of the Flags field the game writes to Status.json during a jump
STATUS_IN_HYPERSPACE_JUMP = 1073741824

# The keys of the test keybindings
GALAXY_MAP_KEY = "m"

# The game plots a route only when select is held, a tap is not enough
SECONDS_OF_A_HELD_KEY = 0.6

CURRENT_SYSTEM = "HIP 115966"
DESTINATION = "Ross 154"
UNKNOWN_SYSTEM = "Nowhere 99"


class FakeGalaxyMap:
    """The galaxy map of the game: the map key opens and closes it, and holding
    select after the name of a system it knows was typed plots the route"""

    def __init__(self, edceleste) -> None:
        self.edceleste = edceleste
        self.is_open = False
        self.typed_name = ""
        self.select_went_down_at = 0.0
        self.pilot_closes_it_after_the_name_is_typed = False
        # What was pressed and typed until the pilot closed the map
        self.log_when_the_pilot_closed_it: list[str] = []
        keyboard = edceleste.fake_keyboard
        keyboard.when_key_goes_down = self.react_to_key_going_down
        keyboard.when_key_is_let_go = self.react_to_key_let_go
        keyboard.when_text_is_typed = self.react_to_typed_text

    def show(self, is_open: bool) -> None:
        self.is_open = is_open
        self.edceleste.write_status_file(gui_focus=GALAXY_MAP if is_open else COCKPIT)

    def react_to_key_going_down(self, key: str) -> None:
        if key == SELECT:
            self.select_went_down_at = time.monotonic()

    def react_to_key_let_go(self, key: str) -> None:
        if key == GALAXY_MAP_KEY:
            self.show(not self.is_open)
        if (
            key == SELECT
            and self.is_open
            and self.typed_name == DESTINATION
            and time.monotonic() - self.select_went_down_at >= SECONDS_OF_A_HELD_KEY
        ):
            write_route_file(self.edceleste, ROUTE_SYSTEMS)

    def react_to_typed_text(self, text: str) -> None:
        if text == "\n":
            return
        self.typed_name = text
        if self.pilot_closes_it_after_the_name_is_typed:
            self.show(False)
            self.log_when_the_pilot_closed_it = list(
                self.edceleste.fake_keyboard.keyboard_log
            )


def typed_texts(keyboard_log: list[str]) -> list[str]:
    return [line for line in keyboard_log if line.startswith("type ")]


def llm_that_plots_a_route_and_relays_the_answer(system_name: str):
    async def plot_the_route_then_relay_the_answer(messages, agent_info):
        tool_answers = [
            part for part in messages[-1].parts if isinstance(part, ToolReturnPart)
        ]
        if not tool_answers:
            yield {
                0: DeltaToolCall(
                    name="perform_game_action",
                    json_args=(
                        '{"action": "PlotRoute", '
                        f'"arguments": {{"system_name": "{system_name}"}}}}'
                    ),
                )
            }
        else:
            yield f"Commander: {tool_answers[0].content}"

    return plot_the_route_then_relay_the_answer


async def commander_is_in_the_cockpit(edceleste, pilot) -> None:
    edceleste.append_journal_event("Location")
    await edceleste.wait_until(
        pilot,
        lambda: CURRENT_SYSTEM in game_state_of_llm(edceleste),
        f"{CURRENT_SYSTEM} as the current system",
    )
    await game_reports_the_ship(edceleste, pilot)


async def a_route_is_already_set(edceleste, pilot) -> None:
    write_route_file(edceleste, ROUTE_SYSTEMS)
    await edceleste.wait_until(
        pilot,
        lambda: f"destination {DESTINATION}" in game_state_of_llm(edceleste),
        f"the route to {DESTINATION} in the game state",
    )


@allure.title(
    "Celeste plots a route on one command, closes the galaxy map and says how many "
    "jumps it has"
)
async def test_should_plot_the_route_close_the_map_and_say_the_jumps(edceleste):
    answer = f"Commander: Route to {DESTINATION} plotted, jumps: 5."

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM plots the route when asked and relays the answer"):
        edceleste.use_scripted_model(
            llm_that_plots_a_route_and_relays_the_answer(DESTINATION)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step(f"And the Commander is in {CURRENT_SYSTEM} with no route"):
            galaxy_map = FakeGalaxyMap(edceleste)
            await commander_is_in_the_cockpit(edceleste, pilot)

        with allure.step("When the Commander asks in COMMS for a route to Ross 154"):
            await send_comms_message(pilot, f"plot a route to {DESTINATION}")

        with allure.step("Then COMMS shows Celeste saying the route has 5 jumps"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And the name was typed into the galaxy map and confirmed"):
            log = edceleste.fake_keyboard.keyboard_log
            assert typed_texts(log) == [f"type {DESTINATION}", "type \n"]

        with allure.step("And the galaxy map was opened once and is closed again"):
            assert log.count(f"keyDown {GALAXY_MAP_KEY}") == 2
            assert not galaxy_map.is_open

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


@allure.title(
    "A system the game does not find is reported as not plotted and the galaxy map "
    "closes"
)
async def test_should_say_the_route_was_not_plotted_for_an_unknown_system(edceleste):
    answer = f"Commander: Route to {UNKNOWN_SYSTEM} was not plotted."

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM plots the route when asked and relays the answer"):
        edceleste.use_scripted_model(
            llm_that_plots_a_route_and_relays_the_answer(UNKNOWN_SYSTEM)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step(f"And a route to {DESTINATION} is already set"):
            galaxy_map = FakeGalaxyMap(edceleste)
            await commander_is_in_the_cockpit(edceleste, pilot)
            await a_route_is_already_set(edceleste, pilot)

        with allure.step("When the Commander asks for a system the game cannot find"):
            await send_comms_message(pilot, f"plot a route to {UNKNOWN_SYSTEM}")

        with allure.step("Then COMMS shows Celeste saying the route was not plotted"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And the galaxy map was opened once and is closed again"):
            log = edceleste.fake_keyboard.keyboard_log
            assert f"type {UNKNOWN_SYSTEM}" in log
            assert log.count(f"keyDown {GALAXY_MAP_KEY}") == 2
            assert not galaxy_map.is_open

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


NOTHING_TO_PLOT = [
    pytest.param(
        CURRENT_SYSTEM,
        f"Commander: You are already in {CURRENT_SYSTEM}, no route is plotted.",
        "already there",
        id="already-there",
    ),
    pytest.param(
        DESTINATION,
        f"Commander: The route to {DESTINATION} is already set, jumps left: 5.",
        "already on the way there",
        id="route-already-set",
    ),
]


@allure.title("Celeste presses nothing when the Commander is {situation}")
@pytest.mark.parametrize("system_name, answer, situation", NOTHING_TO_PLOT)
async def test_should_press_nothing_when_there_is_nothing_to_plot(
    edceleste, system_name, answer, situation
):
    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM plots the route when asked and relays the answer"):
        edceleste.use_scripted_model(
            llm_that_plots_a_route_and_relays_the_answer(system_name)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step(
            f"And the Commander is in {CURRENT_SYSTEM} with a route to {DESTINATION}"
        ):
            FakeGalaxyMap(edceleste)
            await commander_is_in_the_cockpit(edceleste, pilot)
            await a_route_is_already_set(edceleste, pilot)

        with allure.step(f"When the Commander asks for a route to {system_name}"):
            await send_comms_message(pilot, f"plot a route to {system_name}")

        with allure.step(
            f"Then COMMS shows Celeste saying the Commander is {situation}"
        ):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And no key is pressed and nothing is typed in the game"):
            assert edceleste.fake_keyboard.keyboard_log == []

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


@allure.title("Closing the galaxy map by hand stops the route plotting")
async def test_should_stop_when_the_pilot_closes_the_galaxy_map(edceleste):
    answer = "Commander: Galaxy map was closed, route routine stopped"

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM plots the route when asked and relays the answer"):
        edceleste.use_scripted_model(
            llm_that_plots_a_route_and_relays_the_answer(DESTINATION)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the pilot will close the map once the name is typed"):
            galaxy_map = FakeGalaxyMap(edceleste)
            galaxy_map.pilot_closes_it_after_the_name_is_typed = True
            await commander_is_in_the_cockpit(edceleste, pilot)

        with allure.step("When the Commander asks in COMMS for a route to Ross 154"):
            await send_comms_message(pilot, f"plot a route to {DESTINATION}")

        with allure.step("Then COMMS shows Celeste saying the map was closed"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step(
            "And no further key is pressed, the map is not opened or closed again"
        ):
            log = edceleste.fake_keyboard.keyboard_log
            log_after_closing = log[len(galaxy_map.log_when_the_pilot_closed_it) :]
            # The Enter right after the name may go out before the app learns
            # the map is gone, the game reports its screen with a delay
            assert [
                line for line in log_after_closing if line.startswith("keyDown")
            ] == []
            assert log.count(f"keyDown {GALAXY_MAP_KEY}") == 1
            assert not galaxy_map.is_open

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


def bind_camera_move_to_key(
    edceleste, camera_action: str, old_key: str, new_key: str
) -> None:
    binds_file = Path(edceleste.settings.paths.keybindings_path) / "Custom.4.2.binds"
    new_text, changes = re.subn(
        rf'(<{camera_action}>\s*<Primary Device="Keyboard" Key=)"{old_key}"',
        rf'\1"{new_key}"',
        binds_file.read_text(encoding="utf-8"),
    )
    assert changes == 1
    binds_file.write_text(new_text, encoding="utf-8")


CAMERA_MOVES_ON_A_MENU_KEY = [
    pytest.param(
        "CamTranslateForward",
        "Key_UpArrow",
        "Key_W",
        "UI up",
        "Cam translate forward",
        id="ui-up",
    ),
    pytest.param(
        "CamTranslateRight",
        "Key_RightArrow",
        "Key_D",
        "UI right",
        "Cam translate right",
        id="ui-right",
    ),
]


@allure.title(
    "'{menu_move}' on the same key as a galaxy map camera move is reported and "
    "nothing is typed"
)
@pytest.mark.parametrize(
    "camera_action, old_key, new_key, menu_move, camera_move",
    CAMERA_MOVES_ON_A_MENU_KEY,
)
async def test_should_name_the_bindings_to_change_when_a_menu_key_moves_the_camera(
    edceleste, camera_action, old_key, new_key, menu_move, camera_move
):
    answer = (
        f"Commander: Route plotting unavailable: '{menu_move}' and '{camera_move}' "
        "use the same key. Change one of them in the game's control settings."
    )

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step(f"And '{camera_move}' is bound to the key of '{menu_move}'"):
        bind_camera_move_to_key(edceleste, camera_action, old_key, new_key)

    with allure.step("And the LLM plots the route when asked and relays the answer"):
        edceleste.use_scripted_model(
            llm_that_plots_a_route_and_relays_the_answer(DESTINATION)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the Commander is in the cockpit"):
            FakeGalaxyMap(edceleste)
            await commander_is_in_the_cockpit(edceleste, pilot)

        with allure.step("When the Commander asks in COMMS for a route to Ross 154"):
            await send_comms_message(pilot, f"plot a route to {DESTINATION}")

        with allure.step("Then COMMS shows Celeste naming the two bindings"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And no key is pressed and nothing is typed in the game"):
            assert edceleste.fake_keyboard.keyboard_log == []

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


SHIP_STATES_WITHOUT_ROUTE_PLOTTING = [
    pytest.param(
        STATUS_IN_HYPERSPACE_JUMP,
        COCKPIT,
        "the ship is in a hyperspace jump",
        id="hyperspace-jump",
    ),
    pytest.param(0, SYSTEM_MAP, "the screen is system map", id="system-map"),
]


@allure.title("A route is not plotted while {reason}")
@pytest.mark.parametrize("flags, screen, reason", SHIP_STATES_WITHOUT_ROUTE_PLOTTING)
async def test_should_not_plot_a_route_when_the_ship_is_not_ready(
    edceleste, flags, screen, reason
):
    answer = f"Commander: Route plotting unavailable: {reason}."

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM plots the route when asked and relays the answer"):
        edceleste.use_scripted_model(
            llm_that_plots_a_route_and_relays_the_answer(DESTINATION)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step(f"And the game reports that {reason}"):
            FakeGalaxyMap(edceleste)
            edceleste.write_status_file(fuel_main=12.5, flags=flags, gui_focus=screen)
            await edceleste.wait_until(
                pilot,
                lambda: fuel_in_the_hud(pilot.app) == "12.5",
                "12.5 tonnes of fuel in the HUD, the Status.json was read",
            )

        with allure.step("When the Commander asks in COMMS for a route to Ross 154"):
            await send_comms_message(pilot, f"plot a route to {DESTINATION}")

        with allure.step(f"Then COMMS shows Celeste saying {reason}"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And no key is pressed and nothing is typed in the game"):
            assert edceleste.fake_keyboard.keyboard_log == []

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)
