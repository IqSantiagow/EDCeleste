import re
from dataclasses import dataclass

from edceleste.services.models.game_models import FactionModel
from edceleste.services.models.system_factions import SystemFactionsSnapshot
from edceleste.ui.screens.dashboard.view_models.journal_log_view_model import (
    format_thousands,
)

NO_VALUE = "-"
NO_SYSTEM_MESSAGE = "NO DATA"
NO_FACTIONS_MESSAGE = "No factions"

WAR_STATES = ("War", "CivilWar")
BOOM_STATE = "Boom"

# Colour roles, css.tcss turns them into colours.
ROLE_WAR = "war"
ROLE_BOOM = "boom"
ROLE_POSITIVE = "positive"
ROLE_NEGATIVE = "negative"
ROLE_NONE = ""


def readable_game_name(game_name: str | None) -> str:
    """Splits the joined words of the journal: "CivilWar" -> "Civil War". A name
    that already has spaces stays. None, "" and the game's "None" give "-"."""
    if not game_name or game_name == "None":
        return NO_VALUE
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", game_name)


def faction_state_names(faction: FactionModel) -> list[str]:
    """The journal names of every active state of the faction. Without
    ActiveStates it is the single FactionState, which can be "None" or None."""
    if faction.ActiveStates:
        return [active_state.State for active_state in faction.ActiveStates]
    return [faction.FactionState or "None"]


def state_colour_role(state_names: list[str]) -> str:
    """ "war" when any state is War or CivilWar, even next to a boom. "boom"
    for a Boom without a war. Empty string, no colour, for everything else."""
    if any(state_name in WAR_STATES for state_name in state_names):
        return ROLE_WAR
    if BOOM_STATE in state_names:
        return ROLE_BOOM
    return ROLE_NONE


def reputation_colour_role(reputation: float) -> str:
    """ "positive" above 0, "negative" below 0, empty string, no colour, at 0."""
    if reputation > 0:
        return ROLE_POSITIVE
    if reputation < 0:
        return ROLE_NEGATIVE
    return ROLE_NONE


@dataclass(frozen=True, slots=True)
class FactionRowViewModel:
    name: str
    government: str
    allegiance: str
    influence_percent: float
    influence_text: str
    state: str
    state_role: str
    happiness: str
    reputation: str
    reputation_role: str
    is_controlling: bool

    @classmethod
    def from_faction(
        cls, faction: FactionModel, controlling_faction_name: str
    ) -> "FactionRowViewModel":
        """One table row, every cell already a text. The influence fraction of
        the journal becomes a percent with one decimal. All active states are
        listed, separated by ", ". The reputation gets a sign, except 0. The
        faction named like controlling_faction_name is marked as controlling."""
        state_names = faction_state_names(faction)
        influence_percent = faction.Influence * 100
        return cls(
            name=faction.Name,
            government=readable_game_name(faction.Government),
            allegiance=readable_game_name(faction.Allegiance),
            influence_percent=influence_percent,
            influence_text=f"{influence_percent:.1f}%",
            state=", ".join(readable_game_name(name) for name in state_names),
            state_role=state_colour_role(state_names),
            happiness=faction.Happiness_Localised or NO_VALUE,
            reputation=(
                f"{faction.MyReputation:+.1f}" if faction.MyReputation else "0.0"
            ),
            reputation_role=reputation_colour_role(faction.MyReputation),
            is_controlling=faction.Name == controlling_faction_name,
        )


@dataclass(frozen=True, slots=True)
class SystemFactionsViewModel:
    header: str
    # Empty when there is a table to show.
    message: str
    rows: tuple[FactionRowViewModel, ...]

    @classmethod
    def from_snapshot(
        cls, snapshot: SystemFactionsSnapshot
    ) -> "SystemFactionsViewModel":
        """While the system is not known: no header, no rows and
        NO_SYSTEM_MESSAGE. Otherwise the header says allegiance, government and
        population. A system without factions gets NO_FACTIONS_MESSAGE and no
        rows, any other an empty message and one row per faction, the highest
        influence first."""
        if not snapshot.is_system_known:
            return cls("", NO_SYSTEM_MESSAGE, ())

        header = (
            f"ALLEGIANCE {readable_game_name(snapshot.allegiance)}"
            f" · GOVERNMENT {readable_game_name(snapshot.government)}"
            f" · POPULATION {format_thousands(snapshot.population)}"
        )
        if not snapshot.factions:
            return cls(header, NO_FACTIONS_MESSAGE, ())

        factions_by_influence = sorted(
            snapshot.factions, key=lambda faction: faction.Influence, reverse=True
        )
        return cls(
            header,
            "",
            tuple(
                FactionRowViewModel.from_faction(
                    faction, snapshot.controlling_faction_name
                )
                for faction in factions_by_influence
            ),
        )
