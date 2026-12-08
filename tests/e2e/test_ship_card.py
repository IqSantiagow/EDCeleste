import json

import allure
import pytest
from textual.app import App
from textual.widgets import DataTable, Tab, TabbedContent

from tests.e2e.conftest import recorded_journal_line
from tests.e2e.test_ship_log_cards import open_card_id, ship_log_is_full_width

pytestmark = [pytest.mark.anyio, allure.feature("Ship card")]

SHIP_CARD = "ship-log-tab-ship"
LOADOUT_SUB_TAB = "ship-sub-tab-loadout"
CARGO_SUB_TAB = "ship-sub-tab-cargo"

# A repair as the game really wrote it: module names mixed with plain words
REPAIR_OF_COCKPIT_AND_CARGO_HATCH = (
    '{ "timestamp":"2026-02-21T09:07:30Z", "event":"Repair", '
    '"Items":[ "$sidewinder_cockpit_name;", "Hull", '
    '"$modularcargobaydoor_name;", "Wear" ], "Cost":554 }'
)
# Written by hand, there is no recorded sample of a RepairAll
REPAIR_ALL = '{ "timestamp":"2026-02-21T09:07:30Z", "event":"RepairAll", "Cost":554 }'

THREE_DAMAGED_MODULES = {"Thrusters": "25%", "Cargo Hatch": "50%", "Cockpit": "75%"}


def module(slot: str, item: str, health: float = 1.0) -> dict:
    return {"Slot": slot, "Item": item, "On": True, "Priority": 0, "Health": health}


def engineered_frame_shift_drive() -> dict:
    # The engineered drive of the recorded Loadout: long range G5, Mass Manager
    recorded_modules = json.loads(recorded_journal_line("Loadout"))["Modules"]
    return next(
        recorded
        for recorded in recorded_modules
        if recorded["Slot"] == "FrameShiftDrive"
    )


def loadout_line(ship: str, name: str, ident: str, modules: list[dict]) -> str:
    loadout = json.loads(recorded_journal_line("Loadout"))
    loadout.update(
        {"Ship": ship, "ShipName": name, "ShipIdent": ident, "Modules": modules}
    )
    return json.dumps(loadout)


def cobra_loadout_line() -> str:
    return loadout_line(
        "cobramkiii",
        "Night Heron",
        "NH-07",
        [
            module("Armour", "cobramkiii_armour_grade1"),
            module("PaintJob", "paintjob_cobramkiii_black_friday_01"),
            module("MainEngines", "int_engine_size4_class3"),
            engineered_frame_shift_drive(),
            module("Slot01_Size4", "int_cargorack_size3_class1"),
            module("MediumHardpoint1", "hpt_pulselaser_gimbal_medium", health=0.5),
            module("CargoHatch", "modularcargobaydoor"),
        ],
    )


def damaged_sidewinder_loadout_line() -> str:
    return loadout_line(
        "sidewinder",
        "Little Wren",
        "LW-01",
        [
            module("Armour", "sidewinder_armour_grade1"),
            module("MainEngines", "int_engine_size2_class1", health=0.25),
            engineered_frame_shift_drive(),
            module("SmallHardpoint1", "hpt_pulselaser_fixed_small"),
            module("CargoHatch", "modularcargobaydoor", health=0.5),
            module("ShipCockpit", "sidewinder_cockpit", health=0.75),
        ],
    )


def write_modules_file(edceleste, power_by_slot_and_item: list[tuple]) -> None:
    modules_file = {
        "timestamp": "2026-10-23T19:55:02Z",
        "event": "ModuleInfo",
        "Modules": [
            {"Slot": slot, "Item": item, "Power": power, "Priority": 0}
            for slot, item, power in power_by_slot_and_item
        ],
    }
    (edceleste.journal_file.parent / "ModulesInfo.json").write_text(
        json.dumps(modules_file), encoding="utf-8"
    )


def write_cargo_file(edceleste, inventory: list[dict]) -> None:
    cargo_file = {
        "timestamp": "2026-10-23T19:55:02Z",
        "event": "Cargo",
        "Vessel": "Ship",
        "Count": sum(item["Count"] for item in inventory),
        "Inventory": inventory,
    }
    (edceleste.journal_file.parent / "Cargo.json").write_text(
        json.dumps(cargo_file), encoding="utf-8"
    )


# 10 t of the 24 t hold: bought gold, water of a mission and stolen silver
LOADED_HOLD = [
    {"Name": "gold", "Name_Localised": "Gold", "Count": 5, "Stolen": 0},
    {"Name": "water", "Count": 2, "Stolen": 0, "MissionID": 65532},
    {"Name": "silver", "Name_Localised": "Silver", "Count": 3, "Stolen": 3},
]
LOADED_HOLD_ROWS = [
    ["Gold", "5 t", ""],
    ["Water", "2 t", "mission cargo"],
    ["Silver", "3 t", "stolen"],
]


def visible_text(app: App, selector: str) -> str:
    """The text the Commander sees there, empty when it is not on screen"""
    widgets = app.screen.query(selector)
    if not widgets or not widgets.first().region:
        return ""
    return widgets.first().render().plain


def table_rows(app: App, table_id: str) -> list[list[str]]:
    """The rows of a table on screen, empty when the table is not on screen"""
    table = app.screen.query_one(f"#{table_id}", DataTable)
    if not table.region:
        return []
    return [
        [str(cell) for cell in table.get_row_at(row_number)]
        for row_number in range(table.row_count)
    ]


def loadout_table(app: App) -> dict[str, tuple[str, ...]]:
    """Slot -> module, class, power, health, blueprint, experimental effect.
    The fifth column is the drawn health bar and has no text"""
    return {
        row[0]: (row[1], row[2], row[3], row[5], row[6], row[7])
        for row in table_rows(app, "ship-card-loadout-table")
    }


def cargo_table(app: App) -> list[list[str]]:
    return table_rows(app, "ship-card-cargo-table")


def damaged_modules(app: App) -> dict[str, str]:
    """NEEDS ATTENTION of the summary in the rail: module -> health"""
    damaged = {}
    for row in app.screen.query("#ship-log-rail WidgetDamagedModule"):
        texts = [
            label.render().plain.strip() for label in row.query("Label") if label.region
        ]
        if len(texts) == 2:
            damaged[texts[0]] = texts[1]
    return damaged


def needs_attention_texts(app: App) -> list[str]:
    labels = app.screen.query("#ship-summary-damaged Label")
    return [label.render().plain.strip() for label in labels if label.region]


def open_ship_sub_tab_id(app: App) -> str:
    sub_tabs = app.screen.query_one(
        "#ship-log-wide WidgetShipCard TabbedContent", TabbedContent
    )
    return sub_tabs.active


def no_data_texts_in_open_ship_sub_tab(app: App) -> list[str]:
    labels = app.screen.query(
        f"#ship-log-wide #{open_ship_sub_tab_id(app)} .ship-log-no-data"
    )
    return [label.render().plain for label in labels if label.region]


async def open_ship_card_in_the_rail(edceleste, pilot) -> None:
    await pilot.press("f2")
    await edceleste.wait_until(
        pilot,
        lambda: open_card_id(pilot.app) == SHIP_CARD,
        "the SHIP card to open",
    )


async def expand_the_ship_log(edceleste, pilot) -> None:
    await pilot.press("ctrl+e")
    await edceleste.wait_until(
        pilot,
        lambda: (
            ship_log_is_full_width(pilot.app) and open_card_id(pilot.app) == SHIP_CARD
        ),
        "the SHIP card full width",
    )


async def click_ship_sub_tab(edceleste, pilot, sub_tab_id: str) -> None:
    await pilot.click(f"#ship-log-wide #--content-tab-{sub_tab_id}")
    await edceleste.wait_until(
        pilot,
        lambda: open_ship_sub_tab_id(pilot.app) == sub_tab_id,
        f"the {sub_tab_id} sub-tab to open",
    )


@allure.title("The expanded SHIP card shows the modules of the ship the game reports")
async def test_should_show_the_modules_of_the_ship_on_the_expanded_card(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the Commander has the SHIP card open full width"):
            await open_ship_card_in_the_rail(edceleste, pilot)
            await expand_the_ship_log(edceleste, pilot)

        with allure.step("When the game reports a Cobra and the power of its modules"):
            edceleste.append_journal_line(cobra_loadout_line())
            write_modules_file(
                edceleste,
                [
                    ("MainEngines", "int_engine_size4_class3", 4.92),
                    ("FrameShiftDrive", "int_hyperdrive_size3_class5", 0.45),
                    ("Slot01_Size4", "int_cargorack_size3_class1", 0.0),
                    ("MediumHardpoint1", "hpt_pulselaser_gimbal_medium", 0.6),
                    ("CargoHatch", "modularcargobaydoor", 0.6),
                ],
            )

        with allure.step("Then the card lists the modules with their power"):
            await edceleste.wait_until(
                pilot,
                lambda: (
                    len(loadout_table(pilot.app)) == 6
                    and "6.57 MW" in visible_text(pilot.app, "#ship-card-totals")
                ),
                "six modules and a total power of 6.57 MW",
            )

        with allure.step("And the header shows the model, name and ident of the ship"):
            assert visible_text(pilot.app, "#ship-card-header") == (
                "Cobra MkIII · Night Heron · NH-07 · 6 modules · 1 engineered"
            )

        with allure.step(
            "And every module has a readable name, size, power, health and engineering"
        ):
            assert loadout_table(pilot.app) == {
                "Thrusters": ("Thrusters", "4C", "4.92", "100%", "-", "-"),
                "FSD": (
                    "Frame Shift Drive",
                    "3A",
                    "0.45",
                    "100%",
                    "Long Range G5",
                    "Mass Manager",
                ),
                "Slot 1": ("Cargo Rack", "3E", "-", "100%", "-", "-"),
                "Medium Hardpoint 1": (
                    "Pulse Laser  gimbal",
                    "2F",
                    "0.60",
                    "50%",
                    "-",
                    "-",
                ),
                "Armour": ("Lightweight Alloy", "1I", "-", "100%", "-", "-"),
                "Cargo Hatch": ("Cargo Hatch", "-", "0.60", "100%", "-", "-"),
            }

        with allure.step("And the totals show power, jump range, mass and rebuy"):
            totals = visible_text(pilot.app, "#ship-card-totals")
            assert "POWER 6.57 MW" in totals
            assert "MAX JUMP 18.52 ly" in totals
            assert "UNLADEN 180.7 t" in totals
            assert "REBUY 43 151 CR" in totals


@allure.title(
    "A damaged module shows under NEEDS ATTENTION until the Commander repairs it"
)
async def test_should_list_a_damaged_module_until_it_is_repaired(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step(
            "And the SHIP summary lists damaged thrusters, cargo hatch and cockpit"
        ):
            await open_ship_card_in_the_rail(edceleste, pilot)
            edceleste.append_journal_line(damaged_sidewinder_loadout_line())
            await edceleste.wait_until(
                pilot,
                lambda: damaged_modules(pilot.app) == THREE_DAMAGED_MODULES,
                "three damaged modules under NEEDS ATTENTION",
            )

        with allure.step("When the Commander repairs the cockpit and the cargo hatch"):
            edceleste.append_journal_line(REPAIR_OF_COCKPIT_AND_CARGO_HATCH)

        with allure.step("Then only the thrusters still need attention"):
            await edceleste.wait_until(
                pilot,
                lambda: damaged_modules(pilot.app) == {"Thrusters": "25%"},
                "only the thrusters under NEEDS ATTENTION",
            )


@allure.title("After a repair of everything the summary says all modules are at 100%")
async def test_should_say_all_modules_are_at_100_after_a_repair_of_everything(
    edceleste,
):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the SHIP summary lists three damaged modules"):
            await open_ship_card_in_the_rail(edceleste, pilot)
            edceleste.append_journal_line(damaged_sidewinder_loadout_line())
            await edceleste.wait_until(
                pilot,
                lambda: damaged_modules(pilot.app) == THREE_DAMAGED_MODULES,
                "three damaged modules under NEEDS ATTENTION",
            )

        with allure.step("When the Commander repairs everything at once"):
            edceleste.append_journal_line(REPAIR_ALL)

        with allure.step("Then NEEDS ATTENTION says all modules are at 100%"):
            await edceleste.wait_until(
                pilot,
                lambda: needs_attention_texts(pilot.app) == ["all modules at 100%"],
                "'all modules at 100%' under NEEDS ATTENTION",
            )


@allure.title("The CARGO tab follows the hold: unknown, then loaded, then empty")
async def test_should_follow_the_cargo_hold_on_the_cargo_tab(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("And the game reported a ship with a 24 t hold"):
            edceleste.append_journal_line(cobra_loadout_line())

        with allure.step("And the Commander opened the CARGO tab of the SHIP card"):
            await open_ship_card_in_the_rail(edceleste, pilot)
            await expand_the_ship_log(edceleste, pilot)
            await click_ship_sub_tab(edceleste, pilot, CARGO_SUB_TAB)

        with allure.step("And the tab says NO DATA before the game reports cargo"):
            await edceleste.wait_until(
                pilot,
                lambda: no_data_texts_in_open_ship_sub_tab(pilot.app) == ["NO DATA"],
                "NO DATA on the CARGO tab",
            )
            assert cargo_table(pilot.app) == []
            assert visible_text(pilot.app, "#ship-card-hold-text") == ""

        with allure.step(
            "When the Commander loads gold, mission water and stolen silver"
        ):
            write_cargo_file(edceleste, LOADED_HOLD)

        with allure.step("Then the tab lists each commodity with tonnes and notes"):
            await edceleste.wait_until(
                pilot,
                lambda: cargo_table(pilot.app) == LOADED_HOLD_ROWS,
                "gold, water and silver on the CARGO tab",
            )
            assert no_data_texts_in_open_ship_sub_tab(pilot.app) == []

        with allure.step("And it shows 10 of 24 t used and 14 t free"):
            assert visible_text(pilot.app, "#ship-card-hold-text") == (
                "10 / 24 t     FREE 14 t"
            )

        with allure.step("And when the Commander empties the hold"):
            write_cargo_file(edceleste, [])

        with allure.step("Then the tab says the hold is empty, all 24 t free"):
            await edceleste.wait_until(
                pilot,
                lambda: (
                    no_data_texts_in_open_ship_sub_tab(pilot.app) == ["Hold is empty"]
                ),
                "'Hold is empty' on the CARGO tab",
            )
            assert cargo_table(pilot.app) == []
            assert visible_text(pilot.app, "#ship-card-hold-text") == (
                "0 / 24 t     FREE 24 t"
            )


@allure.title(
    "Celeste started in the middle of a session shows the ship, its cargo "
    "and earlier repairs"
)
async def test_should_show_ship_cargo_and_earlier_repairs_after_a_late_start(
    edceleste,
):
    with allure.step(
        "Given the game already wrote a damaged Sidewinder and a repair of its "
        "cockpit and cargo hatch"
    ):
        edceleste.append_journal_event("LoadGame")
        edceleste.append_journal_line(damaged_sidewinder_loadout_line())
        edceleste.append_journal_line(REPAIR_OF_COCKPIT_AND_CARGO_HATCH)

    with allure.step("And it already wrote the module power and the cargo"):
        write_modules_file(
            edceleste, [("MainEngines", "int_engine_size2_class1", 2.52)]
        )
        write_cargo_file(edceleste, LOADED_HOLD)

    async with edceleste.run_app() as pilot:
        await edceleste.open_dashboard(pilot, step_keyword="And")

        with allure.step("When the Commander presses F2 for the SHIP card"):
            await open_ship_card_in_the_rail(edceleste, pilot)

        with allure.step("Then the summary lists only the thrusters as damaged"):
            await edceleste.wait_until(
                pilot,
                lambda: damaged_modules(pilot.app) == {"Thrusters": "25%"},
                "only the thrusters under NEEDS ATTENTION",
            )

        with allure.step(
            "And it shows the ship, power, engineering, weapons and used hold"
        ):
            app = pilot.app
            assert visible_text(app, "#ship-summary-header") == (
                "Sidewinder · Little Wren · LW-01 · 6 modules · 1 engineered"
            )
            assert "POWER   2.52 MW" in visible_text(app, "#ship-summary-totals")
            assert visible_text(app, "#ship-summary-engineered-count") == (
                "ENGINEERED   1 of 6 modules"
            )
            assert visible_text(app, "#ship-summary-engineered-list") == (
                "Frame Shift Drive  Long Range G5"
            )
            assert visible_text(app, "#ship-summary-hardpoints") == "1 x Pulse Laser"
            assert visible_text(app, "#ship-summary-cargo") == "CARGO   10 / 24 t"

        with allure.step("And the expanded card shows the repaired modules at 100%"):
            await expand_the_ship_log(edceleste, pilot)
            await edceleste.wait_until(
                pilot,
                lambda: len(loadout_table(pilot.app)) == 6,
                "six modules on the expanded card",
            )
            table = loadout_table(pilot.app)
            assert table["Cockpit"][3] == "100%"
            assert table["Cargo Hatch"][3] == "100%"
            assert table["Thrusters"][2:4] == ("2.52", "25%")

        with allure.step("And the CARGO tab lists the cargo"):
            await click_ship_sub_tab(edceleste, pilot, CARGO_SUB_TAB)
            await edceleste.wait_until(
                pilot,
                lambda: cargo_table(pilot.app) == LOADED_HOLD_ROWS,
                "gold, water and silver on the CARGO tab",
            )


@allure.title("Before the game reports the ship, the SHIP card says NO DATA")
async def test_should_say_no_data_before_the_game_reports_the_ship(edceleste):
    async with edceleste.run_app() as pilot:
        await edceleste.boot_to_dashboard(pilot)

        with allure.step("When the Commander presses F2 for the SHIP card"):
            await open_ship_card_in_the_rail(edceleste, pilot)

        with allure.step("Then the summary says only NO DATA"):
            await edceleste.wait_until(
                pilot,
                lambda: visible_text(pilot.app, "#ship-summary-message") == "NO DATA",
                "NO DATA in the SHIP summary",
            )
            assert not pilot.app.screen.query_one("#ship-summary-body").region

        with allure.step("And the expanded card opens on LOADOUT, which says NO DATA"):
            await expand_the_ship_log(edceleste, pilot)
            sub_tabs = pilot.app.screen.query("#ship-log-wide WidgetShipCard Tab")
            assert [tab.label_text for tab in sub_tabs.results(Tab)] == [
                "LOADOUT",
                "CARGO",
                "LOCKER",
                "STORED",
            ]
            assert open_ship_sub_tab_id(pilot.app) == LOADOUT_SUB_TAB
            await edceleste.wait_until(
                pilot,
                lambda: no_data_texts_in_open_ship_sub_tab(pilot.app) == ["NO DATA"],
                "NO DATA on the LOADOUT tab",
            )
            assert loadout_table(pilot.app) == {}

        for sub_tab_title, sub_tab_id in [
            ("CARGO", CARGO_SUB_TAB),
            ("LOCKER", "ship-sub-tab-locker"),
            ("STORED", "ship-sub-tab-stored"),
        ]:
            with allure.step(f"And the {sub_tab_title} tab says NO DATA"):
                await click_ship_sub_tab(edceleste, pilot, sub_tab_id)
                await edceleste.wait_until(
                    pilot,
                    lambda: (
                        no_data_texts_in_open_ship_sub_tab(pilot.app) == ["NO DATA"]
                    ),
                    f"NO DATA on the {sub_tab_title} tab",
                )
