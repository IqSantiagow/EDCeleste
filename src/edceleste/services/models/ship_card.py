from dataclasses import dataclass

from edceleste.services.models.game_events import (
    CargoItemModel,
    LoadoutModuleModel,
    ModuleInfoItemModel,
)


@dataclass(frozen=True, slots=True)
class ShipCardSnapshot:
    # False until the game wrote a Loadout.
    is_loadout_known: bool
    ship_type: str
    ship_name: str
    ship_ident: str
    modules: tuple[LoadoutModuleModel, ...]
    # From ModulesInfo.json, matched to the modules by slot and item.
    module_power: tuple[ModuleInfoItemModel, ...]
    unladen_mass: float
    max_jump_range: float
    rebuy_cost: int
    # False until Cargo.json was read, which is not the same as an empty hold.
    is_cargo_known: bool
    cargo: tuple[CargoItemModel, ...]
    cargo_capacity: int
