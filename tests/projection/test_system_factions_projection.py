import unittest
from datetime import datetime

from edceleste.projection.event_projections.system_factions_projection import (
    SystemFactionsProjection,
)
from edceleste.services.models.game_events import FSDJumpEvent, LocationEvent
from edceleste.services.models.game_models import BaseFactionModel, FactionModel
from tests.projection.test_market_projection import make_docked_event


def make_faction(**overrides) -> FactionModel:
    defaults = dict(
        Name="The Winged Hussars",
        FactionState="None",
        Government="Cooperative",
        Influence=0.582,
        Allegiance="Independent",
        Happiness_Localised="Happy",
        MyReputation=21.2,
    )
    defaults.update(overrides)
    return FactionModel(**defaults)


def make_fsd_jump_event(**overrides) -> FSDJumpEvent:
    defaults = dict(
        event="FSDJump",
        timestamp=datetime.now(),
        StarSystem="Beta Sculptoris",
        SystemAddress=1,
        StarPos=[0.0, 0.0, 0.0],
        SystemAllegiance="Independent",
        SystemEconomy_Localised="Refinery",
        SystemSecondEconomy_Localised="Industrial",
        SystemGovernment_Localised="Cooperative",
        SystemSecurity_Localised="Medium Security",
        Population=14182335,
        JumpDist=10.0,
        FuelUsed=1.0,
        FuelLevel=15.0,
        Factions=[make_faction()],
        SystemFaction=BaseFactionModel(Name="The Winged Hussars"),
    )
    defaults.update(overrides)
    return FSDJumpEvent(**defaults)


def make_unpopulated_jump_event() -> FSDJumpEvent:
    return make_fsd_jump_event(
        StarSystem="Empty Reach",
        SystemAllegiance="",
        SystemGovernment_Localised="None",
        Population=0,
        Factions=[],
        SystemFaction=None,
    )


class TestSystemFactionsProjection(unittest.TestCase):
    def test_knows_nothing_before_the_first_jump_or_location(self):
        projection = SystemFactionsProjection()

        projection.process_event(make_docked_event())

        self.assertFalse(projection.is_system_known)
        self.assertEqual(projection.factions, [])

    def test_jump_stores_factions_controlling_faction_and_system_facts(self):
        projection = SystemFactionsProjection()

        projection.process_event(make_fsd_jump_event())

        self.assertTrue(projection.is_system_known)
        self.assertEqual(projection.allegiance, "Independent")
        self.assertEqual(projection.government, "Cooperative")
        self.assertEqual(projection.population, 14182335)
        self.assertEqual(projection.controlling_faction_name, "The Winged Hussars")
        self.assertEqual(projection.factions, [make_faction()])

    def test_location_stores_the_factions_of_the_system(self):
        projection = SystemFactionsProjection()

        projection.process_event(
            LocationEvent(
                event="Location",
                timestamp=datetime.now(),
                StarSystem="HIP 97704",
                SystemAddress=2,
                StarPos=[0.0, 0.0, 0.0],
                Docked=False,
                SystemAllegiance="Independent",
                SystemGovernment_Localised="Anarchy",
                Population=28654,
                Factions=[make_faction(Name="Diamond Frogs")],
                SystemFaction=BaseFactionModel(Name="Diamond Frogs"),
            )
        )

        self.assertTrue(projection.is_system_known)
        self.assertEqual(projection.government, "Anarchy")
        self.assertEqual(projection.controlling_faction_name, "Diamond Frogs")
        self.assertEqual([f.Name for f in projection.factions], ["Diamond Frogs"])

    def test_unpopulated_system_replaces_the_previous_factions(self):
        projection = SystemFactionsProjection()
        projection.process_event(make_fsd_jump_event())

        projection.process_event(make_unpopulated_jump_event())

        self.assertEqual(projection.factions, [])
        self.assertEqual(projection.controlling_faction_name, "")
        self.assertEqual(projection.allegiance, "")
        self.assertEqual(projection.population, 0)

    def test_other_events_keep_the_factions(self):
        projection = SystemFactionsProjection()
        projection.process_event(make_fsd_jump_event())

        projection.process_event(make_docked_event())

        self.assertEqual(projection.factions, [make_faction()])

    def test_adds_nothing_to_the_game_state_text(self):
        projection = SystemFactionsProjection()
        projection.process_event(make_fsd_jump_event())

        self.assertEqual(projection.create_projection(), "")


if __name__ == "__main__":
    unittest.main()
