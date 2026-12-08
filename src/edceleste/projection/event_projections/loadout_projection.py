import logging

from pydantic import BaseModel

from edceleste.projection.event_projections.projection import Projection
from edceleste.services.models.game_events import (
    LoadoutEvent,
    LoadoutModuleModel,
    RepairAllEvent,
    RepairEvent,
)

logger = logging.getLogger(__name__)

FRAME_SHIFT_DRIVE_SLOT = "FrameShiftDrive"


class LoadoutProjection(Projection):
    HULL_HEALTH_PROJECTION = "Ship hull health is at {0:.0%}."

    def __init__(self):
        """Hull starts at 1.0 (100%) and modules start healthy, so no damage is
        reported before the first Loadout event. fsd_module_item stays None
        until a Loadout with a FrameShiftDrive slot arrives. has_read_loadout
        turns True with the first Loadout: before that the ship and its modules
        are not known."""
        self.has_read_loadout = False
        self.ship_type = ""
        self.ship_name = ""
        self.ship_ident = ""
        self.modules: list[LoadoutModuleModel] = []
        self.hull_health = 1.0
        self.unladen_mass = 0.0
        self.cargo_capacity = 0
        self.max_jump_range = 0.0
        self.rebuy_cost = 0
        self.fsd_module_item = None
        self.are_all_modules_healthy = True

    def process_event(self, event: BaseModel) -> None:
        """Three events count, any other is skipped.

        Loadout (game load and every outfitting change or ship swap) sets
        has_read_loadout to True and overwrites every field, the list of modules
        included:
        - all modules are healthy only when every module Health is 1.0 or more,
        - fsd_module_item is the Item of the module in the FrameShiftDrive slot,
          or None when the ship has no such slot.

        RepairAll and Repair set the health of repaired modules back to 1.0,
        because the game writes no new Loadout after a repair:
        - RepairAll repairs every module,
        - Repair repairs the modules named in its Item and Items fields. A name
          is written as "$<module Item>_name;". With both fields empty, and
          before the first Loadout, nothing changes.
        Neither changes the hull health, so the hull health stays as the last
        Loadout said, even after the hull was repaired."""
        if isinstance(event, LoadoutEvent):
            logger.debug("Received loadout event: %s", event)
            self.has_read_loadout = True
            self.ship_type = event.Ship
            self.ship_name = event.ShipName
            self.ship_ident = event.ShipIdent
            self.modules = event.Modules
            self.hull_health = event.HullHealth
            self.unladen_mass = event.UnladenMass
            self.cargo_capacity = event.CargoCapacity
            self.max_jump_range = event.MaxJumpRange
            self.rebuy_cost = event.Rebuy
            self.__remember_whether_all_modules_are_healthy()
            frame_shift_drive = next(
                (
                    module
                    for module in event.Modules
                    if module.Slot == FRAME_SHIFT_DRIVE_SLOT
                ),
                None,
            )
            self.fsd_module_item = frame_shift_drive.Item if frame_shift_drive else None
            return

        if isinstance(event, RepairAllEvent):
            self.__set_full_health_of_repaired_modules(
                {module.Item for module in self.modules}
            )
            return

        if isinstance(event, RepairEvent):
            # "$modularcargobaydoor_name;" is the module "modularcargobaydoor".
            self.__set_full_health_of_repaired_modules(
                {
                    repaired.lower().removeprefix("$").removesuffix("_name;")
                    for repaired in [event.Item, *event.Items]
                }
            )
            return

        logger.debug("Received event but not withing allowed events. Skipping...")

    def __set_full_health_of_repaired_modules(
        self, repaired_item_names: set[str]
    ) -> None:
        """Every module whose Item is in repaired_item_names (both sides are
        lowered here, so any letter case matches) gets Health 1.0, then
        are_all_modules_healthy is counted again. Two modules of the same kind
        are both repaired. The modules are copied, the Loadout event itself
        stays as it was. Names that match no module, like "Hull" or "Wear",
        change nothing."""
        repaired_item_names = {item.lower() for item in repaired_item_names}
        self.modules = [
            module.model_copy(update={"Health": 1.0})
            if module.Item.lower() in repaired_item_names
            else module
            for module in self.modules
        ]
        self.__remember_whether_all_modules_are_healthy()

    def __remember_whether_all_modules_are_healthy(self) -> None:
        """Stores True in are_all_modules_healthy when every module Health is
        1.0 or more, also for a ship with no modules."""
        self.are_all_modules_healthy = all(
            module.Health >= 1.0 for module in self.modules
        )

    def create_projection(self) -> str:
        """Only the hull health goes to the LLM, as a percent. Never empty:
        before the first Loadout it says 100%. The other fields are read by
        GameStateService for the dashboard stats and the SHIP card."""
        return self.HULL_HEALTH_PROJECTION.format(self.hull_health)
