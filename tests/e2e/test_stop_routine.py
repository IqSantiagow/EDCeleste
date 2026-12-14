import logging

import allure
import pytest
from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall
from textual.app import App

from tests.e2e.conftest import (
    comms_entries,
    comms_entry_types,
    history_lines,
    send_comms_message,
)
from tests.e2e.test_instinct_fast_commands import LANDING_GEAR_KEYS
from tests.e2e.test_plot_route import (
    DESTINATION,
    GALAXY_MAP_KEY,
    FakeGalaxyMap,
    commander_is_in_the_cockpit,
    llm_that_plots_a_route_and_relays_the_answer,
)
from tests.e2e.test_request_docking import (
    KEYS_THAT_REQUEST_DOCKING,
    MENU_LEFT,
    UI_FOCUS,
    FakeLeftPanel,
    game_reports_the_ship,
    keys_in_the_log,
    llm_that_requests_docking_and_relays_the_answer,
    wait_for_celestes_answer_in_comms,
    wait_until_celeste_says,
)
from tests.e2e.test_voice_queue import (
    HOLD_THE_KEY,
    TALKING_WAYS,
    start_talking,
    stop_talking,
    turn_on_talking,
)

pytestmark = [pytest.mark.anyio, allure.feature("Push-to-talk stops a running routine")]

REQUEST_DOCKING = "request docking"
LOWER_THE_LANDING_GEAR = "lower the landing gear"
GEAR_ANSWER = "Landing gear deployed, Commander."


def llm_that_requests_docking_or_lowers_the_gear(
    histories_sent_to_llm: list[list[str]],
):
    async def do_what_the_commander_asked(messages, agent_info):
        histories_sent_to_llm.append(history_lines(messages))
        last_parts = messages[-1].parts
        if any(isinstance(part, ToolReturnPart) for part in last_parts):
            yield GEAR_ANSWER
            return

        asked = [p.content for p in last_parts if isinstance(p, UserPromptPart)]
        action = (
            "LandingGearToggle"
            if asked == [LOWER_THE_LANDING_GEAR]
            else "RequestDocking"
        )
        yield {
            0: DeltaToolCall(
                name="perform_game_action", json_args=f'{{"action": "{action}"}}'
            )
        }

    return do_what_the_commander_asked


def is_celeste_thinking(app: App) -> bool:
    return not app.screen.query_one("#comms-thinking-indicator").has_class("hidden")


def pressed_keys(keyboard_log: list[str]) -> list[str]:
    return [line for line in keyboard_log if line.startswith("keyDown")]


def keys_and_texts_sent(keyboard_log: list[str]) -> list[str]:
    return [line for line in keyboard_log if not line.startswith("keyUp")]


async def celeste_is_requesting_docking(edceleste, pilot) -> None:
    await send_comms_message(pilot, REQUEST_DOCKING)
    await edceleste.wait_until(
        pilot,
        lambda: f"keyDown {MENU_LEFT}" in edceleste.fake_keyboard.keyboard_log,
        "the first menu key of the docking request pressed in the game",
        timeout_seconds=10,
    )
    assert is_celeste_thinking(pilot.app)


async def wait_until_the_docking_request_is_over(edceleste, pilot) -> None:
    await edceleste.wait_until(
        pilot,
        lambda: not is_celeste_thinking(pilot.app),
        "'Celeste is thinking...' gone, the docking request is over",
    )


@allure.title(
    "Talking with {way} stops the docking request, and Celeste says and writes nothing"
)
@pytest.mark.parametrize("way", TALKING_WAYS)
async def test_should_stop_docking_silently_when_the_commander_starts_to_talk(
    edceleste, caplog, way
):
    caplog.set_level(logging.INFO)
    histories_sent_to_llm: list[list[str]] = []

    with allure.step("Given game actions are allowed and speech to text is on"):
        edceleste.allow_game_actions()
        turn_on_talking(edceleste, way)

    with allure.step("And the LLM requests docking when asked"):
        edceleste.use_scripted_model(
            llm_that_requests_docking_or_lowers_the_gear(histories_sent_to_llm)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And Celeste is in the middle of requesting docking"):
            FakeLeftPanel(edceleste)
            await game_reports_the_ship(edceleste, pilot)
            await celeste_is_requesting_docking(edceleste, pilot)
            comms_before_talking = comms_entry_types(pilot.app)

        with allure.step(f"When the Commander holds {way}"):
            await start_talking(edceleste, pilot, way)
            keys_when_he_talked = pressed_keys(edceleste.fake_keyboard.keyboard_log)

        with allure.step("Then the docking request is over and no further key is sent"):
            await wait_until_the_docking_request_is_over(edceleste, pilot)
            await pilot.pause(1)
            log = edceleste.fake_keyboard.keyboard_log
            assert pressed_keys(log) == keys_when_he_talked
            assert f"keyDown {UI_FOCUS}" not in log

        with allure.step("And no key stays held down in the game"):
            let_go_keys = [line for line in log if line.startswith("keyUp")]
            assert sorted(let_go_keys) == sorted(
                line.replace("keyDown", "keyUp") for line in pressed_keys(log)
            )

        with allure.step("And Celeste says nothing"):
            assert edceleste.spoken_texts == []

        with allure.step("And COMMS shows no answer and no error"):
            assert comms_entries(pilot.app, "llm-response") == []
            assert comms_entry_types(pilot.app) == comms_before_talking

        with allure.step("And the LLM is not asked again"):
            assert len(histories_sent_to_llm) == 1

        with allure.step("And the app log says the docking routine was interrupted"):
            messages = [record.getMessage() for record in caplog.records]
            assert [
                message
                for message in messages
                if "interrupted" in message and "docking" in message.lower()
            ], "no line about the interrupted docking routine in the app log"

        await stop_talking(edceleste, pilot, way)


@allure.title(
    "The order given right after stopping docking is carried out, and Celeste "
    "remembers the stop"
)
async def test_should_carry_out_the_next_order_and_remember_the_stop(edceleste):
    histories_sent_to_llm: list[list[str]] = []

    with allure.step("Given game actions are allowed and speech to text is on"):
        edceleste.allow_game_actions()
        turn_on_talking(edceleste, HOLD_THE_KEY)

    with allure.step("And the microphone hears 'lower the landing gear'"):
        edceleste.microphone.hears(LOWER_THE_LANDING_GEAR)

    with allure.step("And the LLM does what the Commander asks"):
        edceleste.use_scripted_model(
            llm_that_requests_docking_or_lowers_the_gear(histories_sent_to_llm)
        )

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the Commander held F9 while Celeste requested docking"):
            FakeLeftPanel(edceleste)
            await game_reports_the_ship(edceleste, pilot)
            await celeste_is_requesting_docking(edceleste, pilot)
            await start_talking(edceleste, pilot, HOLD_THE_KEY)
            await wait_until_the_docking_request_is_over(edceleste, pilot)
            keys_after_the_stop = list(edceleste.fake_keyboard.keyboard_log)

        with allure.step("When the Commander says the order and lets go of F9"):
            await stop_talking(edceleste, pilot, HOLD_THE_KEY)

        with allure.step("Then Celeste answers that the landing gear is deployed"):
            await edceleste.wait_until(
                pilot,
                lambda: comms_entries(pilot.app, "llm-response") != [],
                "Celeste's answer about the landing gear in COMMS",
            )
            assert comms_entries(pilot.app, "llm-response") == [GEAR_ANSWER]
            await wait_until_celeste_says(edceleste, pilot, GEAR_ANSWER)

        with allure.step("And the landing gear key is pressed, no docking key"):
            new_keys = edceleste.fake_keyboard.keyboard_log[len(keys_after_the_stop) :]
            assert new_keys == LANDING_GEAR_KEYS

        with allure.step(
            "And Celeste was told about the docking request and that it was stopped"
        ):
            history = histories_sent_to_llm[1]
            assert history[-1] == f"pilot: {LOWER_THE_LANDING_GEAR}"
            assert history[0] == f"pilot: {REQUEST_DOCKING}"
            assert any(
                line.startswith("celeste:")
                and "stopped" in line
                and "docking" in line.lower()
                for line in history
            ), f"no note about the stopped docking request in {history}"


@allure.title(
    "After a stopped docking request, the Commander can ask for docking again and "
    "it is granted"
)
async def test_should_grant_docking_asked_again_after_a_stopped_request(edceleste):
    answer = "Commander: Docking granted at Hammel Terminal, landing pad 44"

    with allure.step("Given game actions are allowed and speech to text is on"):
        edceleste.allow_game_actions()
        turn_on_talking(edceleste, HOLD_THE_KEY)

    with allure.step("And the LLM requests docking when asked and relays the answer"):
        edceleste.use_scripted_model(llm_that_requests_docking_and_relays_the_answer())

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And the Commander stopped a docking request with F9"):
            left_panel = FakeLeftPanel(edceleste)
            await game_reports_the_ship(edceleste, pilot)
            await celeste_is_requesting_docking(edceleste, pilot)
            await start_talking(edceleste, pilot, HOLD_THE_KEY)
            await wait_until_the_docking_request_is_over(edceleste, pilot)
            await stop_talking(edceleste, pilot, HOLD_THE_KEY)
            keys_after_the_stop = list(edceleste.fake_keyboard.keyboard_log)

        with allure.step("And the station will grant the next request"):
            left_panel.station_answers = {
                left_panel.times_selected + 1: ["DockingRequested", "DockingGranted"]
            }

        with allure.step("When the Commander sends 'request docking' again"):
            await send_comms_message(pilot, REQUEST_DOCKING)

        with allure.step("Then COMMS shows Celeste saying docking was granted"):
            await wait_for_celestes_answer_in_comms(edceleste, pilot, answer)

        with allure.step(
            "And the request was made on the open panel and the panel was closed"
        ):
            new_keys = edceleste.fake_keyboard.keyboard_log[len(keys_after_the_stop) :]
            assert new_keys == keys_in_the_log([*KEYS_THAT_REQUEST_DOCKING, UI_FOCUS])


@allure.title(
    "Talking with push-to-talk stops the route plotting, and Celeste says and "
    "writes nothing"
)
async def test_should_stop_plotting_silently_when_the_commander_starts_to_talk(
    edceleste,
):
    llm_requests: list[list[str]] = []
    plot_the_route = llm_that_plots_a_route_and_relays_the_answer(DESTINATION)

    async def plot_the_route_and_count_requests(messages, agent_info):
        llm_requests.append(history_lines(messages))
        async for piece in plot_the_route(messages, agent_info):
            yield piece

    with allure.step("Given game actions are allowed and speech to text is on"):
        edceleste.allow_game_actions()
        turn_on_talking(edceleste, HOLD_THE_KEY)

    with allure.step("And the LLM plots the route when asked"):
        edceleste.use_scripted_model(plot_the_route_and_count_requests)

    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot, step_keyword="And")

        with allure.step("And Celeste is in the middle of plotting a route"):
            galaxy_map = FakeGalaxyMap(edceleste)
            await commander_is_in_the_cockpit(edceleste, pilot)
            await send_comms_message(pilot, f"plot a route to {DESTINATION}")
            await edceleste.wait_until(
                pilot,
                lambda: "keyDown z" in edceleste.fake_keyboard.keyboard_log,
                "the first key pressed in the open galaxy map",
                timeout_seconds=10,
            )
            comms_before_talking = comms_entry_types(pilot.app)

        with allure.step(f"When the Commander holds {HOLD_THE_KEY}"):
            await start_talking(edceleste, pilot, HOLD_THE_KEY)
            sent_when_he_talked = keys_and_texts_sent(
                edceleste.fake_keyboard.keyboard_log
            )

        with allure.step("Then the route plotting is over and nothing more is sent"):
            await edceleste.wait_until(
                pilot,
                lambda: not is_celeste_thinking(pilot.app),
                "'Celeste is thinking...' gone, the route plotting is over",
            )
            await pilot.pause(1.5)
            log = edceleste.fake_keyboard.keyboard_log
            assert keys_and_texts_sent(log) == sent_when_he_talked

        with allure.step("And the galaxy map is left open"):
            assert log.count(f"keyDown {GALAXY_MAP_KEY}") == 1
            assert galaxy_map.is_open

        with allure.step("And no key stays held down in the game"):
            let_go_keys = [line for line in log if line.startswith("keyUp")]
            assert sorted(let_go_keys) == sorted(
                line.replace("keyDown", "keyUp") for line in pressed_keys(log)
            )

        with allure.step("And Celeste says nothing"):
            assert edceleste.spoken_texts == []

        with allure.step("And COMMS shows no answer and no error"):
            assert comms_entries(pilot.app, "llm-response") == []
            assert comms_entry_types(pilot.app) == comms_before_talking

        with allure.step("And the LLM is not asked again"):
            assert len(llm_requests) == 1

        await stop_talking(edceleste, pilot, HOLD_THE_KEY)
