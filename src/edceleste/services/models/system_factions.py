from dataclasses import dataclass

from edceleste.services.models.game_models import FactionModel


@dataclass(frozen=True, slots=True)
class SystemFactionsSnapshot:
    # False until the game said which system we are in.
    is_system_known: bool
    allegiance: str
    government: str
    population: int
    controlling_faction_name: str
    factions: tuple[FactionModel, ...]
