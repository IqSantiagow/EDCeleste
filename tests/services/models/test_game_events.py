import unittest
from datetime import datetime

from pydantic import TypeAdapter

from edceleste.services.models.game_events import (
    LoadoutModuleModel,
    LocationEvent,
    RepairEvent,
    UnknownCheckedEvent,
)
from edceleste.services.models.journal_event import JournalEvent


class StartupLoadingFlagTest(unittest.TestCase):
    def test_game_event_is_live_by_default(self):
        event = UnknownCheckedEvent(event="SomeEvent", timestamp=datetime.now())

        self.assertFalse(event.is_startup_loading)

    def test_event_parsed_from_a_journal_line_is_live(self):
        journal_line = '{"timestamp":"2026-10-18T12:00:00Z","event":"SomeEvent"}'

        event = TypeAdapter(JournalEvent).validate_json(journal_line)

        self.assertFalse(event.is_startup_loading)

    def test_startup_loading_flag_is_left_out_of_every_dump(self):
        # The LLM prompt of an event reaction is the JSON dump of the event.
        # The flag is bookkeeping of the app, the model must not see it.
        event = UnknownCheckedEvent(
            event="SomeEvent", timestamp=datetime.now(), is_startup_loading=True
        )

        self.assertTrue(event.is_startup_loading)
        self.assertNotIn("is_startup_loading", event.model_dump_json())
        self.assertNotIn("is_startup_loading", event.model_dump())


class ShipCardEventsTest(unittest.TestCase):
    def test_parses_real_repair_line_with_its_items_and_cost(self):
        journal_line = (
            '{ "timestamp":"2026-02-21T09:07:30Z", "event":"Repair", '
            '"Items":[ "$sidewinder_cockpit_name;", "Hull", '
            '"$modularcargobaydoor_name;", "Wear" ], "Cost":554 }'
        )

        event = TypeAdapter(JournalEvent).validate_json(journal_line)

        self.assertIsInstance(event, RepairEvent)
        self.assertEqual(len(event.Items), 4)
        self.assertEqual(event.Cost, 554)

    def test_parses_engineering_of_a_loadout_module(self):
        module = LoadoutModuleModel.model_validate_json(
            '{"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size3_class5",'
            '"On":true,"Priority":0,"Health":1.0,"Engineering":{'
            '"Engineer":"Felicity Farseer","BlueprintName":"FSD_LongRange",'
            '"Level":5,"Quality":1.0,'
            '"ExperimentalEffect":"special_fsd_heavy",'
            '"ExperimentalEffect_Localised":"Mass Manager","Modifiers":[]}}'
        )

        self.assertEqual(module.Engineering.BlueprintName, "FSD_LongRange")
        self.assertEqual(module.Engineering.Level, 5)
        self.assertEqual(
            module.Engineering.ExperimentalEffect_Localised, "Mass Manager"
        )


class LocationEventTest(unittest.TestCase):
    def test_parses_a_docked_location_without_distance_from_star(self):
        # Seen in a real journal: the game wrote a docked Location without
        # DistFromStarLS.
        journal_line = (
            '{"timestamp":"2026-02-22T08:33:04Z","event":"Location",'
            '"StarSystem":"HIP 97704","SystemAddress":1,"StarPos":[0,0,0],'
            '"Docked":true,"StationName":"Some Station","MarketID":2}'
        )

        event = TypeAdapter(JournalEvent).validate_json(journal_line)

        self.assertIsInstance(event, LocationEvent)
        self.assertIsNone(event.DistFromStarLS)


if __name__ == "__main__":
    unittest.main()
