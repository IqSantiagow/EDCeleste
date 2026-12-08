from datetime import datetime
import unittest

from edceleste.projection.event_projections.loadout_projection import (
    LoadoutProjection,
)
from edceleste.services.models.game_events import (
    LoadoutEvent,
    RepairAllEvent,
    RepairEvent,
    UnknownCheckedEvent,
)


def _loadout_event(**overrides) -> LoadoutEvent:
    fields = {
        "event": "Loadout",
        "timestamp": datetime.now(),
        "Ship": "cobramkiii",
        "ShipID": 3,
        "ShipName": "",
        "ShipIdent": "",
        "HullValue": 109532,
        "ModulesValue": 753500,
        "HullHealth": 1.0,
        "UnladenMass": 180.671997,
        "CargoCapacity": 24,
        "MaxJumpRange": 18.516312,
        "FuelCapacity": {"Main": 16.0, "Reserve": 0.41},
        "Rebuy": 43151,
        "Modules": [
            {
                "Slot": "MainEngines",
                "Item": "int_engine_size4_class3",
                "On": True,
                "Priority": 0,
                "Health": 1.0,
            },
            {
                "Slot": "FrameShiftDrive",
                "Item": "int_hyperdrive_size3_class5",
                "On": True,
                "Priority": 1,
                "Health": 1.0,
            },
        ],
    }
    fields.update(overrides)
    return LoadoutEvent(**fields)


def _damaged_modules() -> list[dict]:
    """The cargo hatch, the cockpit and the engines, all three damaged."""
    return [
        {"Slot": slot, "Item": item, "On": True, "Priority": 0, "Health": health}
        for slot, item, health in (
            ("CargoHatch", "modularcargobaydoor", 0.5),
            ("ShipCockpit", "sidewinder_cockpit", 0.8),
            ("MainEngines", "int_engine_size4_class3", 0.7),
        )
    ]


def _repair_event(**fields) -> RepairEvent:
    return RepairEvent(event="Repair", timestamp=datetime.now(), **fields)


def _repair_all_event() -> RepairAllEvent:
    return RepairAllEvent(event="RepairAll", timestamp=datetime.now(), Cost=554)


def _healths(loadout_projection: LoadoutProjection) -> list[float]:
    return [module.Health for module in loadout_projection.modules]


class LoadoutProjectionTest(unittest.TestCase):
    def test_should_create_default_projection_before_any_loadout_event(self):
        loadout_projection = LoadoutProjection()

        self.assertEqual(
            "Ship hull health is at 100%.", loadout_projection.create_projection()
        )

    def test_should_track_loadout_fields(self):
        loadout_projection = LoadoutProjection()

        loadout_projection.process_event(_loadout_event())

        self.assertEqual(loadout_projection.hull_health, 1.0)
        self.assertEqual(loadout_projection.unladen_mass, 180.671997)
        self.assertEqual(loadout_projection.cargo_capacity, 24)
        self.assertEqual(loadout_projection.max_jump_range, 18.516312)
        self.assertEqual(loadout_projection.rebuy_cost, 43151)
        self.assertEqual(
            loadout_projection.fsd_module_item, "int_hyperdrive_size3_class5"
        )

    def test_should_report_damaged_module_as_not_all_healthy(self):
        loadout_projection = LoadoutProjection()

        loadout_projection.process_event(
            _loadout_event(
                Modules=[
                    {
                        "Slot": "MainEngines",
                        "Item": "int_engine_size4_class3",
                        "On": True,
                        "Priority": 0,
                        "Health": 0.75,
                    }
                ]
            )
        )

        self.assertFalse(loadout_projection.are_all_modules_healthy)

    def test_should_report_no_fsd_module_when_not_fitted(self):
        loadout_projection = LoadoutProjection()

        loadout_projection.process_event(_loadout_event(Modules=[]))

        self.assertIsNone(loadout_projection.fsd_module_item)

    def test_should_include_hull_health_in_projection(self):
        loadout_projection = LoadoutProjection()

        loadout_projection.process_event(_loadout_event(HullHealth=0.82))

        self.assertEqual(
            "Ship hull health is at 82%.", loadout_projection.create_projection()
        )

    def test_should_ignore_unrelated_events(self):
        loadout_projection = LoadoutProjection()

        loadout_projection.process_event(
            UnknownCheckedEvent(event="SomeEvent", timestamp=datetime.now())
        )

        self.assertEqual(1.0, loadout_projection.hull_health)

    def test_keeps_modules_and_ship_identity_from_loadout(self):
        loadout_projection = LoadoutProjection()

        loadout_projection.process_event(
            _loadout_event(ShipName="Celeste", ShipIdent="CE-01")
        )

        self.assertTrue(loadout_projection.has_read_loadout)
        self.assertEqual("cobramkiii", loadout_projection.ship_type)
        self.assertEqual("Celeste", loadout_projection.ship_name)
        self.assertEqual("CE-01", loadout_projection.ship_ident)
        self.assertEqual(
            ["MainEngines", "FrameShiftDrive"],
            [module.Slot for module in loadout_projection.modules],
        )

    def test_repair_all_sets_every_module_to_full_health(self):
        loadout_projection = LoadoutProjection()
        loadout_projection.process_event(_loadout_event(Modules=_damaged_modules()))

        loadout_projection.process_event(_repair_all_event())

        self.assertEqual([1.0, 1.0, 1.0], _healths(loadout_projection))
        self.assertTrue(loadout_projection.are_all_modules_healthy)

    def test_repair_sets_health_only_of_named_modules(self):
        loadout_projection = LoadoutProjection()
        loadout_projection.process_event(_loadout_event(Modules=_damaged_modules()))

        # The game writes one name as Item and several as Items.
        loadout_projection.process_event(
            _repair_event(Item="$modularcargobaydoor_name;")
        )
        loadout_projection.process_event(
            _repair_event(Items=["$sidewinder_cockpit_name;"])
        )

        self.assertEqual([1.0, 1.0, 0.7], _healths(loadout_projection))
        self.assertFalse(loadout_projection.are_all_modules_healthy)

    def test_repair_of_hull_and_wear_leaves_damaged_modules(self):
        loadout_projection = LoadoutProjection()
        loadout_projection.process_event(_loadout_event(Modules=_damaged_modules()))

        loadout_projection.process_event(_repair_event(Items=["Hull", "Wear"]))

        self.assertEqual([0.5, 0.8, 0.7], _healths(loadout_projection))

    def test_repair_does_not_change_the_loadout_event(self):
        loadout_projection = LoadoutProjection()
        loadout_event = _loadout_event(Modules=_damaged_modules())
        loadout_projection.process_event(loadout_event)

        loadout_projection.process_event(_repair_all_event())

        self.assertEqual(
            [0.5, 0.8, 0.7], [module.Health for module in loadout_event.Modules]
        )


if __name__ == "__main__":
    unittest.main()
