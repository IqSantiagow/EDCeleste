import re
from pathlib import Path

import allure
import pytest
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall

from tests.e2e.conftest import comms_entries, docking_journal_line, send_comms_message
from tests.e2e.test_startup_loading import fuel_in_the_hud

pytestmark = [pytest.mark.anyio, allure.feature("Requesting docking on one command")]

# The bits of the Flags field the game writes to Status.json
STATUS_DOCKED = 1
STATUS_SUPERCRUISE = 16

# The numbers the game writes as GuiFocus to Status.json
COCKPIT = 0
LEFT_PANEL = 2

# The keys of the test keybindings
OPEN_LEFT_PANEL = "1"
PREVIOUS_TAB = "q"
MENU_LEFT = "a"
MENU_RIGHT = "d"
SELECT = "space"
UI_FOCUS = "shiftleft"

# The first try is on the tab that is open, the next ones switch the tab first
KEYS_THAT_REQUEST_DOCKING = [MENU_LEFT, MENU_RIGHT, SELECT]
ONE_TRY_ON_THE_NEXT_TAB = [PREVIOUS_TAB, *KEYS_THAT_REQUEST_DOCKING]

# A docking request takes real seconds: the app waits for the game between keys
SECONDS_FOR_A_DOCKING_REQUEST = 40


class FakeLeftPanel:
    """The left panel of the game: the keys Celeste presses open and close it,
    and the station writes to the journal when select is pressed on a tab"""

    def __init__(self, edceleste) -> None:
        self.edceleste = edceleste
        self.times_selected = 0
        # {on which select: what the station writes to the journal then}
        self.station_answers: dict[int, list[str]] = {}
        self.pilot_closes_it_on_the_first_tab_switch = False
        edceleste.fake_keyboard.when_key_is_let_go = self.react_to_key

    def react_to_key(self, key: str) -> None:
        if key == OPEN_LEFT_PANEL:
            self.edceleste.write_status_file(gui_focus=LEFT_PANEL)
        if key == UI_FOCUS:
            self.edceleste.write_status_file(gui_focus=COCKPIT)
        if key == PREVIOUS_TAB and self.pilot_closes_it_on_the_first_tab_switch:
            self.pilot_closes_it_on_the_first_tab_switch = False
            self.edceleste.write_status_file(gui_focus=COCKPIT)
        if key == SELECT:
            self.times_selected += 1
            for event_name in self.station_answers.get(self.times_selected, []):
                self.edceleste.append_journal_line(docking_journal_line(event_name))


def keys_in_the_log(keys: list[str]) -> list[str]:
    return [f"{move} {key}" for key in keys for move in ("keyDown", "keyUp")]


def llm_that_requests_docking_and_relays_the_answer():
    async def request_docking_then_relay_the_answer(messages, agent_info):
        tool_answers = [
            part for part in messages[-1].parts if isinstance(part, ToolReturnPart)
        ]
        if not tool_answers:
            yield {
                0: DeltaToolCall(
                    name="perform_game_action",
                    json_args='{"action": "RequestDocking"}',
                )
            }
        else:
            yield f"Commander: {tool_answers[0].content}"

    return request_docking_then_relay_the_answer


async def game_reports_the_ship(edceleste, pilot, flags: int = 0) -> None:
    """The game writes Status.json with the pilot in the cockpit. The fuel in the
    HUD shows that Celeste has read it"""
    edceleste.write_status_file(fuel_main=12.5, flags=flags, gui_focus=COCKPIT)
    await edceleste.wait_until(
        pilot,
        lambda: fuel_in_the_hud(pilot.app) == "12.5",
        "12.5 tonnes of fuel in the HUD, the Status.json was read",
    )


async def wait_for_celestes_answer_in_comms(edceleste, pilot, answer: str) -> None:
    await edceleste.wait_until(
        pilot,
        lambda: comms_entries(pilot.app, "llm-response") != [],
        f"Celeste's answer '{answer}' in COMMS",
        timeout_seconds=SECONDS_FOR_A_DOCKING_REQUEST,
    )
    assert comms_entries(pilot.app, "llm-response") == [answer]


async def wait_until_celeste_says(edceleste, pilot, text: str) -> None:
    await edceleste.wait_until(
        pilot,
        lambda: edceleste.spoken_texts != [],
        f"'{text}' handed to the voice engine",
    )
    await pilot.pause(0.5)
    assert edceleste.spoken_texts == [text]


@allure.title(
    "Celeste requests docking, writes it was granted with the pad and closes the panel"
)
async def test_should_request_docking_report_the_grant_and_close_the_panel(edceleste):
    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the station grants docking on the second try"):
            left_panel = FakeLeftPanel(edceleste)
            left_panel.station_answers = {2: ["DockingRequested", "DockingGranted"]}
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step(
            "Then COMMS shows Celeste saying docking was granted, with the station "
            "and the pad"
        ):
            await wait_for_celestes_answer_in_comms(
                edceleste,
                pilot,
                "Commander: Docking granted at Hammel Terminal, landing pad 44",
            )

        with allure.step(
            "And the left panel was opened, the open tab and the next one were "
            "tried and it was closed"
        ):
            assert edceleste.fake_keyboard.keyboard_log == keys_in_the_log(
                [
                    OPEN_LEFT_PANEL,
                    *KEYS_THAT_REQUEST_DOCKING,
                    *ONE_TRY_ON_THE_NEXT_TAB,
                    UI_FOCUS,
                ]
            )

        with allure.step(
            "And only the short ship reply about the grant is said, not the answer"
        ):
            await wait_until_celeste_says(edceleste, pilot, "Docking request granted")


@allure.title(
    "Celeste writes the docking request was denied with the reason and closes the panel"
)
async def test_should_report_the_denial_and_close_the_panel(edceleste):
    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the station denies docking"):
            left_panel = FakeLeftPanel(edceleste)
            left_panel.station_answers = {1: ["DockingRequested", "DockingDenied"]}
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step(
            "Then COMMS shows Celeste saying docking was denied, with the reason"
        ):
            await wait_for_celestes_answer_in_comms(
                edceleste, pilot, "Commander: Docking denied: NoSpace"
            )

        with allure.step(
            "And the left panel was opened, the open tab tried and the panel closed"
        ):
            assert edceleste.fake_keyboard.keyboard_log == keys_in_the_log(
                [OPEN_LEFT_PANEL, *KEYS_THAT_REQUEST_DOCKING, UI_FOCUS]
            )

        with allure.step(
            "And only the short ship reply about the denial is said, not the answer"
        ):
            await wait_until_celeste_says(edceleste, pilot, "Docking request denied")


@allure.title("With no station answering, Celeste says so after trying every tab")
async def test_should_say_no_station_answered_after_trying_every_tab(edceleste):
    answer = "Commander: No station answered the docking request."

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And no station answers the request"):
            FakeLeftPanel(edceleste)
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step("Then COMMS shows Celeste saying no station answered"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step(
            "And the open tab and six more tabs were tried and the left panel was "
            "closed"
        ):
            assert edceleste.fake_keyboard.keyboard_log == keys_in_the_log(
                [
                    OPEN_LEFT_PANEL,
                    *KEYS_THAT_REQUEST_DOCKING,
                    *ONE_TRY_ON_THE_NEXT_TAB * 6,
                    UI_FOCUS,
                ]
            )

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


@allure.title("Closing the left panel by hand stops the docking request")
async def test_should_stop_when_the_pilot_closes_the_left_panel(edceleste):
    answer = "Commander: Left panel was closed, docking routine stopped"

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the pilot will close the panel during the first try"):
            left_panel = FakeLeftPanel(edceleste)
            left_panel.pilot_closes_it_on_the_first_tab_switch = True
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step("Then COMMS shows Celeste saying the panel was closed"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step(
            "And no second tab is tried and the app does not touch the panel again"
        ):
            # The app learns the screen once a second, so the rest of the second
            # try may still be pressed after the first try on the open tab
            log = edceleste.fake_keyboard.keyboard_log
            assert log.count(f"keyDown {OPEN_LEFT_PANEL}") == 1
            assert log.count(f"keyDown {PREVIOUS_TAB}") == 1
            assert log.count(f"keyDown {SELECT}") <= 2
            assert f"keyDown {UI_FOCUS}" not in log

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


@allure.title("Celeste writes the docking request was cancelled and closes the panel")
async def test_should_report_a_cancelled_request_and_close_the_panel(edceleste):
    answer = "Commander: Docking request cancelled"

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the game cancels the request"):
            left_panel = FakeLeftPanel(edceleste)
            left_panel.station_answers = {1: ["DockingRequested", "DockingCancelled"]}
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step("Then COMMS shows Celeste saying the request was cancelled"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And the left panel was opened, one tab tried and closed"):
            assert edceleste.fake_keyboard.keyboard_log == keys_in_the_log(
                [OPEN_LEFT_PANEL, *KEYS_THAT_REQUEST_DOCKING, UI_FOCUS]
            )

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


SHIP_STATES_WITHOUT_DOCKING = [
    pytest.param(STATUS_SUPERCRUISE, "in supercruise", id="supercruise"),
    pytest.param(STATUS_DOCKED, "docked", id="docked"),
]


@allure.title("Docking is not requested while the ship is {ship_state}")
@pytest.mark.parametrize("flags, ship_state", SHIP_STATES_WITHOUT_DOCKING)
async def test_should_not_request_docking_when_the_ship_cannot_dock(
    edceleste, flags, ship_state
):
    answer = f"Commander: Docking request unavailable: the ship is {ship_state}."

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step(f"And the game reports the ship {ship_state}"):
            await game_reports_the_ship(edceleste, pilot, flags=flags)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step(f"Then COMMS shows Celeste saying the ship is {ship_state}"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And no key is pressed in the game"):
            assert edceleste.fake_keyboard.keyboard_log == []

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


@allure.title("With game actions off, Celeste does not request docking")
async def test_should_not_request_docking_when_game_actions_are_off(edceleste):
    answer = "Commander: Game actions are disabled by the user."

    with allure.step("Given game actions are off, as they are by default"):
        assert not edceleste.settings.game_actions.enabled

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the game reports the ship flying near a station"):
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step("Then COMMS shows Celeste saying game actions are off"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And no key is pressed in the game"):
            assert edceleste.fake_keyboard.keyboard_log == []

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)


def bind_menu_select_only_to_the_joystick(edceleste) -> None:
    binds_file = Path(edceleste.settings.paths.keybindings_path) / "Custom.4.2.binds"
    new_text, changes = re.subn(
        r'(<UI_Select>\s*<Primary )Device="Keyboard" Key="Key_Space"',
        r'\1Device="SaitekX52" Key="Joy_1"',
        binds_file.read_text(encoding="utf-8"),
    )
    assert changes == 1
    binds_file.write_text(new_text, encoding="utf-8")


@allure.title("A docking key without a keyboard binding stops the request at once")
async def test_should_not_request_docking_when_a_key_is_not_on_the_keyboard(
    edceleste,
):
    answer = "Commander: UI_Select is not bound to a keyboard key."

    with allure.step("Given game actions are allowed in the settings"):
        edceleste.allow_game_actions()

    with allure.step("And menu select is bound only to the joystick"):
        bind_menu_select_only_to_the_joystick(edceleste)

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the game reports the ship flying near a station"):
            await game_reports_the_ship(edceleste, pilot)

        with allure.step("When the Commander sends 'request docking' in COMMS"):
            await send_comms_message(pilot, "request docking")

        with allure.step("Then COMMS shows Celeste naming the key without a binding"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step("And no key is pressed, the left panel does not even open"):
            assert edceleste.fake_keyboard.keyboard_log == []

        with allure.step("And Celeste says it out loud"):
            await wait_until_celeste_says(edceleste, pilot, answer)
