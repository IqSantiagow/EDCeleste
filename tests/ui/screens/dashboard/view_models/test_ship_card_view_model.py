import unittest

from edceleste.services.models.game_events import (
    CargoItemModel,
    LoadoutEngineeringModel,
    ModuleInfoItemModel,
)
from edceleste.ui.screens.dashboard.view_models.ship_card_view_model import (
    ShipCardViewModel,
)
from tests.use_cases.dashboard.game_stats_fixtures import (
    make_loadout_module,
    make_ship_card_snapshot,
)

FRAGMENT_CANNON = "hpt_slugshot_gimbal_small"
LONG_RANGE_DRIVE = LoadoutEngineeringModel(
    BlueprintName="FSD_LongRange",
    Level=5,
    ExperimentalEffect_Localised="Mass Manager",
)


def make_card(**overrides) -> ShipCardViewModel:
    return ShipCardViewModel.from_snapshot(make_ship_card_snapshot(**overrides))


class ShipCardModulesTest(unittest.TestCase):
    def test_without_loadout_the_card_says_no_data(self):
        card = make_card(
            is_loadout_known=False, ship_type="", ship_name="", ship_ident=""
        )

        self.assertEqual(card.loadout_message, "NO DATA")
        self.assertEqual(card.header, "")
        self.assertEqual(card.rows, ())

    def test_module_row_takes_name_class_and_mount_from_outfitting_file(self):
        card = make_card(
            modules=(make_loadout_module("MediumHardpoint1", FRAGMENT_CANNON),)
        )

        row = card.rows[0]
        self.assertEqual(row.name, "Fragment Cannon")
        self.assertEqual(row.name_with_mount, "Fragment Cannon  gimbal")
        self.assertEqual(row.size_and_rating, "1E")

    def test_cargo_hatch_and_cockpit_get_a_name_and_no_class(self):
        card = make_card(
            modules=(
                make_loadout_module("CargoHatch", "modularcargobaydoor"),
                make_loadout_module("ShipCockpit", "cobramkiii_cockpit"),
            )
        )

        self.assertEqual(
            [(row.name, row.size_and_rating) for row in card.rows],
            [("Cargo Hatch", "-"), ("Cockpit", "-")],
        )

    def test_cosmetic_slots_are_not_listed(self):
        card = make_card(
            modules=(
                make_loadout_module("PaintJob", "paintjob_cobramkiii_black"),
                make_loadout_module("VesselVoice", "voicepack_verity"),
                make_loadout_module("Decal1", "decal_explorer_elite"),
                make_loadout_module("CargoHatch", "modularcargobaydoor"),
            )
        )

        self.assertEqual([row.name for row in card.rows], ["Cargo Hatch"])

    def test_rows_are_ordered_core_optional_hardpoints_utility_rest(self):
        card = make_card(
            modules=tuple(
                make_loadout_module(slot, "unknown_item")
                for slot in (
                    "Armour",
                    "TinyHardpoint1",
                    "MediumHardpoint1",
                    "Slot01_Size4",
                    "FrameShiftDrive",
                    "PowerPlant",
                )
            )
        )

        self.assertEqual(
            [row.slot for row in card.rows],
            [
                "Power Plant",
                "FSD",
                "Slot 1",
                "Medium Hardpoint 1",
                "Utility 1",
                "Armour",
            ],
        )

    def test_power_comes_from_modules_info_of_the_same_slot_and_item(self):
        card = make_card(
            modules=(
                make_loadout_module("PowerDistributor", "int_powerdistributor"),
                make_loadout_module("Radar", "int_sensors_size3_class1"),
            ),
            module_power=(
                # An old file of another ship: same slot, another module.
                ModuleInfoItemModel(
                    Slot="PowerDistributor", Item="another_module", Power=9.9
                ),
                ModuleInfoItemModel(
                    Slot="Radar", Item="Int_Sensors_Size3_Class1", Power=0.22
                ),
            ),
        )

        self.assertEqual([row.power for row in card.rows], ["-", "0.22"])
        self.assertEqual(card.power_text, "0.22 MW")

    def test_damaged_module_never_reads_100_percent(self):
        card = make_card(
            modules=(
                make_loadout_module("CargoHatch", "modularcargobaydoor", Health=0.999),
            )
        )

        self.assertTrue(card.rows[0].is_damaged)
        self.assertEqual(card.rows[0].health_text, "99%")

    def test_engineered_module_shows_blueprint_grade_and_experimental_effect(self):
        card = make_card(
            modules=(
                make_loadout_module(
                    "FrameShiftDrive",
                    "int_hyperdrive_size3_class5",
                    Engineering=LONG_RANGE_DRIVE,
                ),
                make_loadout_module("CargoHatch", "modularcargobaydoor"),
            )
        )

        drive, cargo_hatch = card.rows
        self.assertEqual(drive.blueprint, "Long Range G5")
        self.assertEqual(drive.experimental_effect, "Mass Manager")
        self.assertEqual(cargo_hatch.blueprint, "-")
        self.assertEqual(cargo_hatch.experimental_effect, "-")

    def test_summary_lists_seven_engineered_modules_and_counts_the_rest(self):
        card = make_card(
            modules=tuple(
                make_loadout_module(
                    f"Slot0{number}_Size3",
                    "int_hyperdrive_size3_class5",
                    Engineering=LONG_RANGE_DRIVE,
                )
                for number in range(1, 10)
            )
        )

        engineered_lines = card.engineered_list_text.split("\n")
        self.assertEqual(len(engineered_lines), 8)
        self.assertEqual(engineered_lines[-1], "+ 2 more")
        self.assertEqual(card.engineered_count_text, "9 of 9 modules")

    def test_hardpoints_count_weapons_by_name_without_utility_mounts(self):
        card = make_card(
            modules=(
                make_loadout_module("MediumHardpoint1", FRAGMENT_CANNON),
                make_loadout_module("SmallHardpoint1", FRAGMENT_CANNON),
                make_loadout_module("TinyHardpoint1", "hpt_chafflauncher_tiny"),
            )
        )

        self.assertEqual(card.hardpoints_text, "2 x Fragment Cannon")


class ShipCardCargoTest(unittest.TestCase):
    def test_cargo_says_no_data_before_the_file_and_empty_for_an_empty_hold(self):
        unknown_cargo = make_card(is_cargo_known=False)
        empty_hold = make_card(is_cargo_known=True, cargo=())

        self.assertEqual(unknown_cargo.cargo_message, "NO DATA")
        self.assertEqual(empty_hold.cargo_message, "Hold is empty")

    def test_cargo_note_marks_mission_and_stolen_cargo(self):
        card = make_card(
            cargo=(
                CargoItemModel(
                    Name="gold",
                    Name_Localised="Gold",
                    Count=3,
                    Stolen=1,
                    MissionID=7,
                ),
                CargoItemModel(Name="water", Count=2),
            ),
            cargo_capacity=24,
        )

        self.assertEqual(
            [(row.commodity, row.amount, row.note) for row in card.cargo_rows],
            [("Gold", "3 t", "mission cargo · stolen"), ("Water", "2 t", "")],
        )
        self.assertEqual(card.cargo_message, "")
        self.assertEqual(card.cargo_text, "5 / 24 t")
        self.assertEqual(card.free_cargo_text, "FREE 19 t")

    def test_unknown_cargo_says_no_data_instead_of_the_hold_numbers(self):
        card = make_card(is_cargo_known=False, cargo_capacity=24)

        self.assertFalse(card.is_cargo_known)
        self.assertEqual(card.cargo_text, "NO DATA")
