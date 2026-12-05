from pydantic import BaseModel

from edceleste.projection.event_projections.projection import Projection
from edceleste.services.models.game_events import FSDJumpEvent, LocationEvent
from edceleste.services.models.game_models import FactionModel


class SystemFactionsProjection(Projection):
    def __init__(self):
        """Nothing is known about the system until the first FSDJump or
        Location: is_system_known is False, allegiance, government and
        controlling_faction_name are "", population is 0 and factions is an
        empty list."""
        self.is_system_known = False
        self.allegiance = ""
        self.government = ""
        self.population = 0
        self.controlling_faction_name = ""
        self.factions: list[FactionModel] = []

    def process_event(self, event: BaseModel) -> None:
        """FSDJump and Location set is_system_known to True and overwrite the
        allegiance, government, population, name of the controlling faction and
        the list of factions (in the order of the journal), so nothing of the
        previous system stays. A value the event does not have becomes "", 0 or
        an empty list, as for an unpopulated system. Any other event is
        skipped. Returns nothing, publishes nothing."""
        if not isinstance(event, (FSDJumpEvent, LocationEvent)):
            return

        self.is_system_known = True
        self.allegiance = event.SystemAllegiance or ""
        self.government = event.SystemGovernment_Localised or ""
        self.population = event.Population or 0
        self.controlling_faction_name = (
            event.SystemFaction.Name if event.SystemFaction else ""
        )
        self.factions = event.Factions

    def create_projection(self) -> str:
        """Always an empty string: the factions are only shown on the SYS card,
        they are not part of the game state text for the LLM."""
        return ""
