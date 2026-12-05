import json

import allure
import pytest
from textual.app import App
from textual.color import Color
from textual.widgets import Label, Tab, TabbedContent

from tests.e2e.conftest import recorded_journal_line, ship_log_events
from tests.e2e.test_ship_log_cards import open_card_id, ship_log_is_full_width

pytestmark = [pytest.mark.anyio, allure.feature("System card")]

SYS_CARD = "ship-log-tab-sys"
FACTIONS_SUB_TAB = "system-sub-tab-factions"
CONTROLLING_MARKER = "★"

# The columns of the factions table, from left to right
FACTION_CELLS = (
    "faction-name",
    "faction-government",
    "faction-allegiance",
    "faction-influence",
    "faction-state",
    "faction-happiness",
    "faction-reputation",
)

# The factions of the recorded FSDJump to Beta Sculptoris, strongest first
WINGED_HUSSARS = (
    "★ The Winged Hussars",
    "Cooperative",
    "Independent",
    "58.2%",
    "-",
    "Happy",
    "+21.2",
)
# These two have the same influence, so their order between them is free
TWO_FACTIONS_WITH_THE_SAME_INFLUENCE = [
    (
        "  Beta Sculptoris Fortune Corporation",
        "Corporate",
        "Empire",
        "10.9%",
        "Civil War",
        "Happy",
        "+8.0",
    ),
    (
        "  The Bright Star Squad",
        "Dictatorship",
        "Empire",
        "10.9%",
        "Expansion, Civil War",
        "Happy",
        "+0.3",
    ),
]
THREE_WEAKEST_FACTIONS = [
    (
        "  Beta Sculptoris Patrons of Law",
        "Patronage",
        "Empire",
        "8.8%",
        "-",
        "Happy",
        "+0.3",
    ),
    (
        "  Beta Sculptoris Democrats",
        "Democracy",
        "Independent",
        "6.8%",
        "-",
        "Happy",
        "0.0",
    ),
    (
        "  Beta Sculptoris Purple Brotherhood",
        "Anarchy",
        "Independent",
        "4.4%",
        "-",
        "-",
        "0.0",
    ),
]
BETA_SCULPTORIS_FACTION_NAMES = [
    "Beta Sculptoris Democrats",
    "Beta Sculptoris Fortune Corporation",
    "Beta Sculptoris Patrons of Law",
    "Beta Sculptoris Purple Brotherhood",
    "The Bright Star Squad",
    "The Winged Hussars",
]
BETA_SCULPTORIS_HEADER = (
    "ALLEGIANCE Independent · GOVERNMENT Cooperative · POPULATION 14 182 335"
)

# The factions of the recorded Location in HIP 115966, strongest first
HIP_115966_FACTION_NAMES = [
    "King Gorgoth's Monarchy",
    "Beta Sculptoris Fortune Corporation",
    "The Winged Hussars",
]
HIP_115966_HEADER = "ALLEGIANCE Empire · GOVERNMENT Patronage · POPULATION 2 098 285"


def faction_name_labels(app: App) -> list[str]:
    """The faction column as the Commander sees it, with the controlling marker"""
    labels = app.screen.query("#ship-log-wide WidgetFactionRow .faction-name")
    return [label.render().plain for label in labels if label.region]


def faction_names(app: App) -> list[str]:
    return [
        name.removeprefix(CONTROLLING_MARKER).strip()
        for name in faction_name_labels(app)
    ]


def controlling_faction_names(app: App) -> list[str]:
    return [
        name.removeprefix(CONTROLLING_MARKER).strip()
        for name in faction_name_labels(app)
        if name.startswith(CONTROLLING_MARKER)
    ]


def faction_table(app: App) -> list[tuple[str, ...]]:
    return [
        tuple(row.query_one(f".{cell}", Label).render().plain for cell in FACTION_CELLS)
        for row in app.screen.query("#ship-log-wide WidgetFactionRow")
        if row.region
    ]


def card_header(app: App) -> str:
    return app.screen.query_one("#system-card-header", Label).render().plain


def card_message(app: App) -> str:
    """The message in place of the table, empty when none is on screen"""
    message = app.screen.query_one("#system-card-message", Label)
    return message.render().plain if message.region else ""


def open_sub_tab_id(app: App) -> str:
    sub_tabs = app.screen.query_one(
        "#ship-log-wide WidgetSystemCard TabbedContent", TabbedContent
    )
    return sub_tabs.active


def texts_in_open_sub_tab(app: App) -> list[str]:
    labels = app.screen.query(f"#ship-log-wide #{open_sub_tab_id(app)} Label")
    return [label.render().plain for label in labels if label.region]


def faction_cell_colour(app: App, faction_name: str, cell: str) -> Color:
    for row in app.screen.query("#ship-log-wide WidgetFactionRow"):
        if faction_name in row.query_one(".faction-name", Label).render().plain:
            return row.query_one(f".{cell}", Label).styles.color
    raise AssertionError(f"No row of {faction_name} on the SYS card")


def theme_colour(app: App, colour_name: str) -> Color:
    return Color.parse(app.theme_variables[colour_name])


def jump_to_a_system_with_war_boom_and_calm() -> str:
    jump = json.loads(recorded_journal_line("FSDJump"))
    faction = {
        "Government": "Corporate",
        "Allegiance": "Independent",
        "Happiness": "$Faction_HappinessBand2;",
        "Happiness_Localised": "Happy",
    }
    jump["Factions"] = [
        {
            **faction,
            "Name": "Red War Company",
            "FactionState": "War",
            "ActiveStates": [{"State": "War"}],
            "Influence": 0.5,
            "MyReputation": -35.0,
        },
        {
            **faction,
            "Name": "Green Boom Company",
            "FactionState": "Boom",
            "ActiveStates": [{"State": "Boom"}],
            "Influence": 0.3,
            "MyReputation": 42.0,
        },
        {
            **faction,
            "Name": "Calm Company",
            "FactionState": "None",
            "Influence": 0.2,
            "MyReputation": 0.0,
        },
    ]
    jump["SystemFaction"] = {"Name": "Calm Company"}
    del jump["Conflicts"]
    return json.dumps(jump)


def jump_to_an_unpopulated_system() -> str:
    jump = json.loads(recorded_journal_line("FSDJump"))
    jump.update(
        {
            "StarSystem": "Col 285 Sector AB-C d1",
            "SystemAllegiance": "",
            "SystemEconomy": "$economy_None;",
            "SystemEconomy_Localised": "None",
            "SystemSecondEconomy": "$economy_None;",
            "SystemSecondEconomy_Localised": "None",
            "SystemGovernment": "$government_None;",
            "SystemGovernment_Localised": "None",
            "SystemSecurity": "$GAlAXY_MAP_INFO_state_anarchy;",
            "SystemSecurity_Localised": "Anarchy",
            "Population": 0,
        }
    )
    for field_of_a_populated_system in [
        "Factions",
        "SystemFaction",
        "Conflicts",
        "ControllingPower",
        "Powers",
        "PowerplayState",
        "PowerplayStateControlProgress",
        "PowerplayStateReinforcement",
        "PowerplayStateUndermining",
    ]:
        del jump[field_of_a_populated_system]
    return json.dumps(jump)


def docked_location_without_distance_from_star() -> str:
    location = json.loads(recorded_journal_line("Location"))
    assert location["Docked"] is True
    del location["DistFromStarLS"]
    return json.dumps(location)


@allure.title("After a jump the SYS card shows the system and its factions")
async def test_should_show_the_system_and_its_factions_strongest_first(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the game wrote a jump to Beta Sculptoris"):
            edceleste.append_journal_event("FSDJump")
            await edceleste.wait_until(
                pilot,
                lambda: "FSDJump" in ship_log_events(pilot.app),
                "FSDJump in the ship log",
            )

        with allure.step("When the Commander presses F5 for the SYS card"):
            await pilot.press("f5")

        with allure.step("Then the SYS card opens with the six factions"):
            await edceleste.wait_until(
                pilot,
                lambda: (
                    sorted(faction_names(pilot.app)) == BETA_SCULPTORIS_FACTION_NAMES
                ),
                "the six factions of Beta Sculptoris on the SYS card",
            )
            assert open_card_id(pilot.app) == SYS_CARD

        with allure.step(
            "And the header shows the allegiance, government and population"
        ):
            assert card_header(pilot.app) == BETA_SCULPTORIS_HEADER

        with allure.step(
            "And the factions are listed strongest first with all their facts"
        ):
            table = faction_table(pilot.app)
            assert table[0] == WINGED_HUSSARS
            assert sorted(table[1:3]) == sorted(TWO_FACTIONS_WITH_THE_SAME_INFLUENCE)
            assert table[3:] == THREE_WEAKEST_FACTIONS

        with allure.step("And only The Winged Hussars is marked as controlling"):
            assert controlling_faction_names(pilot.app) == ["The Winged Hussars"]


@allure.title(
    "War shows red, boom green, and reputation red when negative "
    "and green when positive"
)
async def test_should_colour_war_boom_and_reputation(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the Commander opened the SYS card with F5"):
            await pilot.press("f5")
            await edceleste.wait_until(
                pilot,
                lambda: open_card_id(pilot.app) == SYS_CARD,
                "the SYS card to open",
            )

        with allure.step(
            "When the game writes a jump to a system with a war, a boom and a calm "
            "faction"
        ):
            edceleste.append_journal_line(jump_to_a_system_with_war_boom_and_calm())

        with allure.step("Then the SYS card lists the three factions"):
            await edceleste.wait_until(
                pilot,
                lambda: (
                    faction_names(pilot.app)
                    == ["Red War Company", "Green Boom Company", "Calm Company"]
                ),
                "the three factions on the SYS card",
            )
            red = theme_colour(pilot.app, "error")
            green = theme_colour(pilot.app, "success")

        with allure.step("And the war state and the negative reputation are red"):
            war = "Red War Company"
            assert faction_cell_colour(pilot.app, war, "faction-state") == red
            assert faction_cell_colour(pilot.app, war, "faction-reputation") == red

        with allure.step("And the boom state and the positive reputation are green"):
            boom = "Green Boom Company"
            assert faction_cell_colour(pilot.app, boom, "faction-state") == green
            assert faction_cell_colour(pilot.app, boom, "faction-reputation") == green

        with allure.step("And the calm state and the zero reputation are neither"):
            calm = "Calm Company"
            for cell in ["faction-state", "faction-reputation"]:
                assert faction_cell_colour(pilot.app, calm, cell) not in [red, green]


@allure.title(
    "F5 opens the SYS card full width on FACTIONS and the other sub-tabs say NO DATA"
)
async def test_should_open_the_sys_card_full_width_on_the_factions_sub_tab(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the game has not named a system yet"):
            await edceleste.wait_until(
                pilot,
                lambda: ship_log_events(pilot.app) == ["LoadGame"],
                "only LoadGame in the ship log",
            )

        with allure.step("And the ship log sits in the rail"):
            assert not ship_log_is_full_width(pilot.app)

        with allure.step("When the Commander presses F5"):
            await pilot.press("f5")

        with allure.step("Then the SYS card opens full width"):
            await edceleste.wait_until(
                pilot,
                lambda: ship_log_is_full_width(pilot.app),
                "the ship log to open full width",
            )
            assert open_card_id(pilot.app) == SYS_CARD

        with allure.step("And it has the sub-tabs OVERVIEW, BODIES, FACTIONS, SIGNALS"):
            sub_tabs = pilot.app.screen.query("#ship-log-wide WidgetSystemCard Tab")
            assert [tab.label_text for tab in sub_tabs.results(Tab)] == [
                "OVERVIEW",
                "BODIES",
                "FACTIONS",
                "SIGNALS",
            ]

        with allure.step("And it is open on FACTIONS, which says NO DATA"):
            await edceleste.wait_until(
                pilot,
                lambda: texts_in_open_sub_tab(pilot.app) == ["NO DATA"],
                "NO DATA on the FACTIONS sub-tab",
            )
            assert open_sub_tab_id(pilot.app) == FACTIONS_SUB_TAB
            assert faction_names(pilot.app) == []

        with allure.step("When the Commander presses Ctrl+E"):
            await pilot.press("ctrl+e")
            await pilot.pause()

        with allure.step("Then the SYS card stays full width"):
            assert ship_log_is_full_width(pilot.app)
            assert open_card_id(pilot.app) == SYS_CARD

        for sub_tab_title, sub_tab_id in [
            ("OVERVIEW", "system-sub-tab-overview"),
            ("BODIES", "system-sub-tab-bodies"),
            ("SIGNALS", "system-sub-tab-signals"),
        ]:
            with allure.step(f"When the Commander clicks {sub_tab_title}"):
                await pilot.click(f"#ship-log-wide #--content-tab-{sub_tab_id}")

            with allure.step(f"Then the {sub_tab_title} sub-tab says NO DATA"):
                await edceleste.wait_until(
                    pilot,
                    lambda: (
                        open_sub_tab_id(pilot.app) == sub_tab_id
                        and texts_in_open_sub_tab(pilot.app) == ["NO DATA"]
                    ),
                    f"NO DATA on the {sub_tab_title} sub-tab",
                )

            with allure.step("And the Commander is still on the SYS card, full width"):
                assert open_card_id(pilot.app) == SYS_CARD
                assert ship_log_is_full_width(pilot.app)


@allure.title("An open SYS card changes when the game reports a new location")
async def test_should_change_the_open_sys_card_on_a_new_location(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the SYS card is open on the factions of Beta Sculptoris"):
            edceleste.append_journal_event("FSDJump")
            await pilot.press("f5")
            await edceleste.wait_until(
                pilot,
                lambda: (
                    sorted(faction_names(pilot.app)) == BETA_SCULPTORIS_FACTION_NAMES
                ),
                "the six factions of Beta Sculptoris on the SYS card",
            )

        with allure.step("When the game writes Location in HIP 115966"):
            edceleste.append_journal_event("Location")

        with allure.step("Then the card shows only the three factions of HIP 115966"):
            await edceleste.wait_until(
                pilot,
                lambda: faction_names(pilot.app) == HIP_115966_FACTION_NAMES,
                "the three factions of HIP 115966 on the SYS card",
            )

        with allure.step("And the header shows the facts of HIP 115966"):
            assert card_header(pilot.app) == HIP_115966_HEADER

        with allure.step("And King Gorgoth's Monarchy is marked as controlling"):
            assert controlling_faction_names(pilot.app) == ["King Gorgoth's Monarchy"]


@allure.title("A jump to an unpopulated system shows No factions")
async def test_should_say_no_factions_after_a_jump_to_an_unpopulated_system(
    edceleste,
):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the SYS card is open on the factions of Beta Sculptoris"):
            edceleste.append_journal_event("FSDJump")
            await pilot.press("f5")
            await edceleste.wait_until(
                pilot,
                lambda: (
                    sorted(faction_names(pilot.app)) == BETA_SCULPTORIS_FACTION_NAMES
                ),
                "the six factions of Beta Sculptoris on the SYS card",
            )

        with allure.step("When the game writes a jump to an unpopulated system"):
            edceleste.append_journal_line(jump_to_an_unpopulated_system())

        with allure.step("Then the card says No factions"):
            await edceleste.wait_until(
                pilot,
                lambda: card_message(pilot.app) == "No factions",
                "No factions on the SYS card",
            )

        with allure.step("And the header shows a population of 0"):
            assert card_header(pilot.app).endswith("POPULATION 0")
            assert "Independent" not in card_header(pilot.app)

        with allure.step("And no faction of the previous system is left"):
            await edceleste.wait_until(
                pilot,
                lambda: faction_names(pilot.app) == [],
                "an empty factions table",
            )


@allure.title(
    "Celeste started in the middle of a session shows the factions "
    "of the current system"
)
async def test_should_show_the_factions_of_the_current_system_after_a_late_start(
    edceleste,
):
    with allure.step(
        "Given the game already wrote Location in HIP 115966 and then a jump to "
        "Beta Sculptoris"
    ):
        for event_name in ["LoadGame", "Location", "FSDJump"]:
            edceleste.append_journal_event(event_name)

    async with edceleste.run_app() as pilot:
        await edceleste.open_dashboard(pilot, step_keyword="And")

        with allure.step("When the Commander presses F5 for the SYS card"):
            await pilot.press("f5")

        with allure.step("Then the card shows only the factions of Beta Sculptoris"):
            await edceleste.wait_until(
                pilot,
                lambda: (
                    sorted(faction_names(pilot.app)) == BETA_SCULPTORIS_FACTION_NAMES
                ),
                "the six factions of Beta Sculptoris on the SYS card",
            )

        with allure.step("And the header shows the facts of Beta Sculptoris"):
            assert card_header(pilot.app) == BETA_SCULPTORIS_HEADER


@allure.title(
    "A docked location without the distance from the star still shows the factions"
)
async def test_should_show_the_factions_of_a_docked_location_without_star_distance(
    edceleste,
):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step(
            "When the game writes a docked Location without the distance from the star"
        ):
            edceleste.append_journal_line(docked_location_without_distance_from_star())

        with allure.step("Then the ship log shows Location"):
            await edceleste.wait_until(
                pilot,
                lambda: "Location" in ship_log_events(pilot.app),
                "Location in the ship log",
            )

        with allure.step("And the SYS card, opened with F5, shows its factions"):
            await pilot.press("f5")
            await edceleste.wait_until(
                pilot,
                lambda: faction_names(pilot.app) == HIP_115966_FACTION_NAMES,
                "the three factions of HIP 115966 on the SYS card",
            )
            assert card_header(pilot.app) == HIP_115966_HEADER
