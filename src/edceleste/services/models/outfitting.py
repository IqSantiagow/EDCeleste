"""Names, sizes and ratings of ship modules.

outfitting.csv next to this file is an unchanged copy of outfitting.csv from
https://github.com/EDCD/FDevIDs (downloaded 2026-12-08).
"""

import csv
from dataclasses import dataclass
from functools import cache
from pathlib import Path

OUTFITTING_CSV_PATH = Path(__file__).with_name("outfitting.csv")


@dataclass(frozen=True, slots=True)
class OutfittingModule:
    name: str
    # "Fixed", "Gimballed", "Turreted" or "" for what is not a weapon.
    mount: str
    # The size as a digit and the rating as a letter, like "5" and "A".
    size: str
    rating: str
    # Filled only for armour and other modules of one ship.
    ship: str


@cache
def load_outfitting_modules_by_item() -> dict[str, OutfittingModule]:
    """Reads outfitting.csv once and keeps the result. The key is the symbol of
    the row in lower case, which is the Item of a Loadout module. Rows of the
    "mercgear" category are skipped: they reuse the symbol of a normal module
    under the name of a special variant."""
    with OUTFITTING_CSV_PATH.open(encoding="utf-8-sig", newline="") as csv_file:
        return {
            row["symbol"].lower(): OutfittingModule(
                name=row["name"],
                mount=row["mount"],
                size=row["class"],
                rating=row["rating"],
                ship=row["ship"],
            )
            for row in csv.DictReader(csv_file)
            if row["category"] != "mercgear"
        }


def find_outfitting_module(item: str) -> OutfittingModule | None:
    """The module with this Item, in any letter case. None when the file does
    not have it, e.g. a cockpit, the cargo hatch or a paint job."""
    return load_outfitting_modules_by_item().get(item.lower())
