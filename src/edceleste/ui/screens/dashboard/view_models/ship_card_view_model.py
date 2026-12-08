import re
from collections import Counter
from dataclasses import dataclass

from edceleste.services.models.game_events import (
    CargoItemModel,
    LoadoutModuleModel,
)
from edceleste.services.models.outfitting import find_outfitting_module
from edceleste.services.models.ship_card import ShipCardSnapshot
from edceleste.ui.screens.dashboard.view_models.journal_log_view_model import (
    format_thousands,
)
from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    NO_VALUE,
    readable_game_name,
)

NO_DATA_MESSAGE = "NO DATA"
EMPTY_HOLD_MESSAGE = "Hold is empty"
ALL_MODULES_HEALTHY_TEXT = "all modules at 100%"
# The rail lists this many engineered modules, the rest as "+ N more".
MAX_ENGINEERED_MODULES_IN_SUMMARY = 7

# Slots that only change the looks or the voice, they are not shown.
COSMETIC_SLOT_PREFIXES = (
    "Bobble",
    "Decal",
    "EngineColour",
    "NamePlate",
    "PaintJob",
    "ShipID",
    "ShipKit",
    "ShipName",
    "StringLights",
    "VesselVoice",
    "WeaponColour",
)

# The core slots in the order of the table.
CORE_SLOT_LABELS = {
    "PowerPlant": "Power Plant",
    "MainEngines": "Thrusters",
    "FrameShiftDrive": "FSD",
    "LifeSupport": "Life Support",
    "PowerDistributor": "Power Distributor",
    "Radar": "Sensors",
    "FuelTank": "Fuel Tank",
}
OTHER_SLOT_LABELS = {
    "ShipCockpit": "Cockpit",
    "PlanetaryApproachSuite": "Approach Suite",
}

WEAPON_MOUNT_WORDS = {"Fixed": "fixed", "Gimballed": "gimbal", "Turreted": "turret"}


def slot_label(slot: str) -> str:
    """ "MainEngines" -> "Thrusters", "Slot01_Size4" -> "Slot 1",
    "TinyHardpoint2" -> "Utility 2", "MediumHardpoint1" -> "Medium Hardpoint 1".
    Any other slot is its name split into words."""
    known_label = CORE_SLOT_LABELS.get(slot) or OTHER_SLOT_LABELS.get(slot)
    if known_label:
        return known_label
    if optional_slot := re.fullmatch(r"Slot(\d+)_Size\d+", slot):
        return f"Slot {int(optional_slot[1])}"
    if utility_slot := re.fullmatch(r"TinyHardpoint(\d+)", slot):
        return f"Utility {utility_slot[1]}"
    if hardpoint_slot := re.fullmatch(r"(\w+?)Hardpoint(\d+)", slot):
        return f"{hardpoint_slot[1]} Hardpoint {hardpoint_slot[2]}"
    return readable_game_name(slot)


def slot_sort_key(module: LoadoutModuleModel) -> tuple[int, int, str]:
    """The order of the table: core modules, optional slots, hardpoints,
    utility mounts, then the rest (armour, cockpit, cargo hatch)."""
    core_slots = list(CORE_SLOT_LABELS)
    if module.Slot in core_slots:
        return (0, core_slots.index(module.Slot), "")
    if module.Slot.startswith(("Slot", "Military")):
        return (1, 0, module.Slot)
    if module.Slot.startswith("TinyHardpoint"):
        return (3, 0, module.Slot)
    if "Hardpoint" in module.Slot:
        return (2, 0, module.Slot)
    return (4, 0, module.Slot)


def module_name(item: str) -> str:
    """The name from outfitting.csv, without the mount. The cargo hatch and the
    cockpits are not in the file and are named here. Anything else unknown
    keeps its internal name."""
    outfitting_module = find_outfitting_module(item)
    if outfitting_module:
        return outfitting_module.name
    if item.lower() == "modularcargobaydoor":
        return "Cargo Hatch"
    if item.lower().endswith("_cockpit"):
        return "Cockpit"
    return item


def module_name_with_mount(item: str) -> str:
    """The module name, and for a weapon its mount, like "Beam Laser  fixed"."""
    outfitting_module = find_outfitting_module(item)
    mount_word = outfitting_module and WEAPON_MOUNT_WORDS.get(outfitting_module.mount)
    if mount_word:
        return f"{module_name(item)}  {mount_word}"
    return module_name(item)


def module_size_and_rating(item: str) -> str:
    """Like "5A". "-" for a module that outfitting.csv does not have."""
    outfitting_module = find_outfitting_module(item)
    if not outfitting_module:
        return NO_VALUE
    return outfitting_module.size + outfitting_module.rating


def blueprint_text(module: LoadoutModuleModel) -> str:
    """ "FSD_LongRange" level 5 -> "Long Range G5": the part before the first
    "_" is the kind of module and is dropped. "-" without engineering."""
    if not module.Engineering:
        return NO_VALUE
    blueprint = module.Engineering.BlueprintName.split("_", 1)[-1].replace("_", " ")
    return f"{readable_game_name(blueprint)} G{module.Engineering.Level}"


def ship_model_name(snapshot: ShipCardSnapshot) -> str:
    """The ship of the armour module according to outfitting.csv, like "Cobra
    MkIII". Without it the internal ship name of the Loadout."""
    for module in snapshot.modules:
        outfitting_module = find_outfitting_module(module.Item)
        if module.Slot == "Armour" and outfitting_module and outfitting_module.ship:
            return outfitting_module.ship
    return snapshot.ship_type


@dataclass(frozen=True, slots=True)
class ShipModuleRowViewModel:
    slot: str
    name: str
    name_with_mount: str
    size_and_rating: str
    power: str
    health_fraction: float
    health_text: str
    blueprint: str
    experimental_effect: str
    is_damaged: bool
    is_engineered: bool
    is_weapon: bool

    @classmethod
    def from_module(
        cls, module: LoadoutModuleModel, power_draw: float
    ) -> "ShipModuleRowViewModel":
        """One table row, every cell already a text. The health percent is
        rounded down, so a damaged module never reads 100%. A power draw of 0
        is "-". A weapon sits in a hardpoint that is not a utility mount."""
        engineering = module.Engineering
        experimental_effect = engineering and engineering.ExperimentalEffect_Localised
        return cls(
            slot=slot_label(module.Slot),
            name=module_name(module.Item),
            name_with_mount=module_name_with_mount(module.Item),
            size_and_rating=module_size_and_rating(module.Item),
            power=f"{power_draw:.2f}" if power_draw else NO_VALUE,
            health_fraction=module.Health,
            health_text=f"{int(module.Health * 100)}%",
            blueprint=blueprint_text(module),
            experimental_effect=experimental_effect or NO_VALUE,
            is_damaged=module.Health < 1.0,
            is_engineered=engineering is not None,
            is_weapon="Hardpoint" in module.Slot
            and not module.Slot.startswith("TinyHardpoint"),
        )


@dataclass(frozen=True, slots=True)
class CargoRowViewModel:
    commodity: str
    amount: str
    note: str

    @classmethod
    def from_cargo_item(cls, item: CargoItemModel) -> "CargoRowViewModel":
        """The localised name, or the game name with a capital letter. The note
        says "mission cargo" and / or "stolen", else it is empty."""
        notes = []
        if item.MissionID is not None:
            notes.append("mission cargo")
        if item.Stolen:
            notes.append("stolen")
        return cls(
            commodity=item.Name_Localised or item.Name.capitalize(),
            amount=f"{item.Count} t",
            note=" · ".join(notes),
        )


@dataclass(frozen=True, slots=True)
class ShipCardViewModel:
    # Empty when there are modules to show.
    loadout_message: str
    header: str
    rows: tuple[ShipModuleRowViewModel, ...]
    power_text: str
    max_jump_text: str
    unladen_mass_text: str
    rebuy_text: str
    damaged_rows: tuple[ShipModuleRowViewModel, ...]
    engineered_count_text: str
    engineered_list_text: str
    hardpoints_text: str
    # Empty when there is cargo to show.
    cargo_message: str
    cargo_rows: tuple[CargoRowViewModel, ...]
    # False until Cargo.json was read, then the hold bar is not shown.
    is_cargo_known: bool
    # NO_DATA_MESSAGE while the cargo is unknown.
    cargo_text: str
    cargo_percent: float
    free_cargo_text: str

    @classmethod
    def from_snapshot(cls, snapshot: ShipCardSnapshot) -> "ShipCardViewModel":
        """The SHIP card for both of its widgets.

        1. Cosmetic slots are dropped, the other modules are sorted like the
           table and get the power draw ModulesInfo.json has for the same slot
           and item (so an old file of another ship matches nothing).
        2. The total power is the sum over the shown modules.
        3. The summary texts: damaged and engineered modules, weapons counted
           by name.
        4. The cargo: NO_DATA_MESSAGE until Cargo.json was read, else
           EMPTY_HOLD_MESSAGE for an empty hold. While the cargo is unknown
           cargo_text is NO_DATA_MESSAGE too, so no used or free space is
           claimed.

        Without a Loadout, loadout_message is NO_DATA_MESSAGE, the header is
        empty and there are no module rows."""
        power_by_slot_and_item = {
            (module.Slot, module.Item.lower()): module.Power
            for module in snapshot.module_power
        }
        shown_modules = sorted(
            (
                module
                for module in snapshot.modules
                if not module.Slot.startswith(COSMETIC_SLOT_PREFIXES)
            ),
            key=slot_sort_key,
        )
        power_draws = [
            power_by_slot_and_item.get((module.Slot, module.Item.lower()), 0.0)
            for module in shown_modules
        ]
        rows = tuple(
            ShipModuleRowViewModel.from_module(module, power_draw)
            for module, power_draw in zip(shown_modules, power_draws, strict=True)
        )

        engineered_rows = [row for row in rows if row.is_engineered]
        engineered_lines = [
            f"{row.name}  {row.blueprint}"
            for row in engineered_rows[:MAX_ENGINEERED_MODULES_IN_SUMMARY]
        ]
        if len(engineered_rows) > MAX_ENGINEERED_MODULES_IN_SUMMARY:
            hidden_count = len(engineered_rows) - MAX_ENGINEERED_MODULES_IN_SUMMARY
            engineered_lines.append(f"+ {hidden_count} more")

        weapon_counts = Counter(row.name for row in rows if row.is_weapon)
        hardpoints_text = "\n".join(
            f"{count} x {name}" for name, count in weapon_counts.items()
        )

        used_cargo = sum(item.Count for item in snapshot.cargo)
        capacity = snapshot.cargo_capacity
        if not snapshot.is_cargo_known:
            cargo_message = NO_DATA_MESSAGE
        elif not snapshot.cargo:
            cargo_message = EMPTY_HOLD_MESSAGE
        else:
            cargo_message = ""

        header_parts = (
            ship_model_name(snapshot),
            snapshot.ship_name.strip(),
            snapshot.ship_ident.strip(),
            f"{len(rows)} modules",
            f"{len(engineered_rows)} engineered",
        )
        header = " · ".join(part for part in header_parts if part)

        return cls(
            loadout_message="" if snapshot.is_loadout_known else NO_DATA_MESSAGE,
            header=header if snapshot.is_loadout_known else "",
            rows=rows,
            power_text=f"{sum(power_draws):.2f} MW" if any(power_draws) else NO_VALUE,
            max_jump_text=f"{snapshot.max_jump_range:.2f} ly",
            unladen_mass_text=f"{snapshot.unladen_mass:.1f} t",
            rebuy_text=f"{format_thousands(snapshot.rebuy_cost)} CR",
            damaged_rows=tuple(row for row in rows if row.is_damaged),
            engineered_count_text=f"{len(engineered_rows)} of {len(rows)} modules",
            engineered_list_text="\n".join(engineered_lines),
            hardpoints_text=hardpoints_text or NO_VALUE,
            cargo_message=cargo_message,
            cargo_rows=tuple(
                CargoRowViewModel.from_cargo_item(item) for item in snapshot.cargo
            ),
            is_cargo_known=snapshot.is_cargo_known,
            cargo_text=f"{used_cargo} / {capacity} t"
            if snapshot.is_cargo_known
            else NO_DATA_MESSAGE,
            cargo_percent=used_cargo / capacity * 100 if capacity else 0.0,
            free_cargo_text=f"FREE {max(capacity - used_cargo, 0)} t",
        )
