from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from edceleste.services.models.game_events import (
    ApproachBodyEvent,
    ApproachSettlementEvent,
    CommanderEvent,
    DiedEvent,
    DockedEvent,
    DockingCancelledEvent,
    DockingDeniedEvent,
    DockingGrantedEvent,
    DockingRequestedEvent,
    DockingTimeoutEvent,
    FSDJumpEvent,
    FSDTargetEvent,
    FuelScoopEvent,
    GameEvent,
    LeaveBodyEvent,
    LoadedGameEvent,
    LoadoutEvent,
    LocationEvent,
    PromotionEvent,
    RankEvent,
    RefuelAllEvent,
    RepairAllEvent,
    RepairEvent,
    ReputationEvent,
    ReservoirReplenishedEvent,
    ResurrectEvent,
    StartJumpEvent,
    SupercruiseDestinationDropEvent,
    SupercruiseEntryEvent,
    SupercruiseExitEvent,
    UndockedEvent,
    UnknownCheckedEvent,
)
from edceleste.services.models.rank_ladders import (
    COMBAT_RANKS,
    EXPLORATION_RANKS,
    TRADE_RANKS,
    rank_name,
)

# Entry category. It doubles as the filter value and as the row's CSS class,
# so it has to match ui/css.tcss (WidgetShipLogRow.log-nav and friends).
CATEGORY_NAV = "log-nav"
CATEGORY_COMBAT = "log-combat"
CATEGORY_OTHER = "log-other"


def format_thousands(value: int) -> str:
    """1284 -> '1 284'"""
    return f"{value:,}".replace(",", " ")


def read_system_name(event: GameEvent) -> str:
    """System name for the SYSTEM column.

    Only events that actually carry a system name fill it in. We do not
    remember the last known system - this view model is stateless.
    FSDTarget gives the system we jump to next, not the one we are in.
    Empty string when the event has no system.
    """
    if isinstance(event, FSDTargetEvent):
        return event.Name
    return getattr(event, "StarSystem", None) or ""


def _details_fsd_jump(event: FSDJumpEvent) -> str:
    """Like "Arrived · 8.42 ly travelled"."""
    return f"Arrived · {event.JumpDist:.2f} ly travelled"


def _details_start_jump(event: StartJumpEvent) -> str:
    """Like "Hyperspace charging → Sol · class G". Without a star class the
    " · class" part is left out. A supercruise jump only says
    "Supercruise charging"."""
    if event.JumpType != "Hyperspace":
        return "Supercruise charging"
    if event.StarClass:
        return f"Hyperspace charging → {event.StarSystem} · class {event.StarClass}"
    return f"Hyperspace charging → {event.StarSystem}"


def _details_fsd_target(event: FSDTargetEvent) -> str:
    """Like "Class K · 3 jumps left" - the next hop of the plotted route."""
    return f"Class {event.StarClass} · {event.RemainingJumpsInRoute} jumps left"


def _details_docked(event: DockedEvent) -> str:
    """Like "Jameson Memorial · Orbis"."""
    return f"{event.StationName} · {event.StationType}"


def _details_undocked(event: UndockedEvent) -> str:
    """Only the station name."""
    return event.StationName


def _details_docking_requested(event: DockingRequestedEvent) -> str:
    """Like "Jameson Memorial · requested"."""
    return f"{event.StationName} · requested"


def _details_docking_granted(event: DockingGrantedEvent) -> str:
    """Like "Jameson Memorial · pad 12"."""
    return f"{event.StationName} · pad {event.LandingPad}"


def _details_docking_denied(event: DockingDeniedEvent) -> str:
    """Like "Jameson Memorial · denied: NoSpace" - the reason as the game
    wrote it."""
    return f"{event.StationName} · denied: {event.Reason}"


def _details_docking_cancelled(event: DockingCancelledEvent) -> str:
    """Like "Jameson Memorial · cancelled"."""
    return f"{event.StationName} · cancelled"


def _details_docking_timeout(event: DockingTimeoutEvent) -> str:
    """Like "Jameson Memorial · timed out"."""
    return f"{event.StationName} · timed out"


def _details_location(event: LocationEvent) -> str:
    """Docked at a known station -> "Docked · <station>". Near a body ->
    "At <body>". Otherwise "In open space"."""
    if event.Docked and event.StationName:
        return f"Docked · {event.StationName}"
    if event.Body:
        return f"At {event.Body}"
    return "In open space"


def _details_supercruise_entry(event: SupercruiseEntryEvent) -> str:
    """Always the same text, the event has nothing else worth showing."""
    return "Left normal space"


def _details_supercruise_exit(event: SupercruiseExitEvent) -> str:
    """Like "Dropped at <body>"."""
    return f"Dropped at {event.Body}"


def _details_supercruise_destination_drop(
    event: SupercruiseDestinationDropEvent,
) -> str:
    """Readable drop place (raw Type when there is no localised name),
    plus " · threat 2" when the place has a threat level."""
    place = event.Type_Localised or event.Type
    if event.Threat:
        return f"{place} · threat {event.Threat}"
    return place


def _details_approach_body(event: ApproachBodyEvent) -> str:
    """Like "Approaching <body>"."""
    return f"Approaching {event.Body}"


def _details_leave_body(event: LeaveBodyEvent) -> str:
    """Like "Leaving <body>"."""
    return f"Leaving {event.Body}"


def _details_approach_settlement(event: ApproachSettlementEvent) -> str:
    """Only the settlement name."""
    return event.Name


def _details_fuel_scoop(event: FuelScoopEvent) -> str:
    """Like "+5.00 T scooped · total 32.0 T"."""
    return f"+{event.Scooped:.2f} T scooped · total {event.Total:.1f} T"


def _details_refuel_all(event: RefuelAllEvent) -> str:
    """Like "Topped off · 1 284 CR"."""
    return f"Topped off · {format_thousands(event.Cost)} CR"


def _details_reservoir_replenished(event: ReservoirReplenishedEvent) -> str:
    """Like "Main 30.5 T · reservoir 0.63 T"."""
    return f"Main {event.FuelMain:.1f} T · reservoir {event.FuelReservoir:.2f} T"


def _details_loadout(event: LoadoutEvent) -> str:
    """Like "<ship name> · hull 100% · jump 32.15 ly"."""
    return (
        f"{event.ShipName} · hull {event.HullHealth:.0%} · "
        f"jump {event.MaxJumpRange:.2f} ly"
    )


def _details_repair(event: RepairEvent | RepairAllEvent) -> str:
    """Like "Repaired · 1 284 CR"."""
    return f"Repaired · {format_thousands(event.Cost)} CR"


def _details_loaded_game(event: LoadedGameEvent) -> str:
    """Like "<commander> · <ship name> · 1 284 CR"."""
    return (
        f"{event.Commander} · {event.ShipName} · {format_thousands(event.Credits)} CR"
    )


def _details_commander(event: CommanderEvent) -> str:
    """Like "CMDR <name>"."""
    return f"CMDR {event.Name}"


def _details_rank(event: RankEvent) -> str:
    """Like "Combat Harmless · Trade Broker · Explore Scout" - rank numbers
    turned into names."""
    return (
        f"Combat {rank_name(COMBAT_RANKS, event.Combat)} · "
        f"Trade {rank_name(TRADE_RANKS, event.Trade)} · "
        f"Explore {rank_name(EXPLORATION_RANKS, event.Explore)}"
    )


# A promotion carries only the ranks that changed. We have names for the three
# main ladders - anything else falls back to a bare number.
_PROMOTION_RANK_FIELDS = (
    "Combat",
    "Trade",
    "Explore",
    "Soldier",
    "Exobiologist",
    "Empire",
    "Federation",
    "CQC",
)

_PROMOTION_LADDERS = {
    "Combat": COMBAT_RANKS,
    "Trade": TRADE_RANKS,
    "Explore": EXPLORATION_RANKS,
}


def _details_promotion(event: PromotionEvent) -> str:
    """Only the ranks the event carries, in _PROMOTION_RANK_FIELDS
    order, e.g. "Combat rank → Expert". The three main ladders get a
    name, the others a bare "rank 4". Empty when no rank is set."""
    promoted_texts = []
    for field_name in _PROMOTION_RANK_FIELDS:
        new_rank = getattr(event, field_name)
        if new_rank is None:
            continue
        ladder = _PROMOTION_LADDERS.get(field_name)
        readable_rank = rank_name(ladder, new_rank) if ladder else f"rank {new_rank}"
        promoted_texts.append(f"{field_name} rank → {readable_rank}")
    return " · ".join(promoted_texts)


def _details_reputation(event: ReputationEvent) -> str:
    """Like "Emp 12.0% · Fed 3.5% · Ind 0.0% · Ali 40.2%"."""
    return (
        f"Emp {event.Empire:.1f}% · Fed {event.Federation:.1f}% · "
        f"Ind {event.Independent:.1f}% · Ali {event.Alliance:.1f}%"
    )


def _details_died(event: DiedEvent) -> str:
    """Like "Destroyed by <killer>", or just "Destroyed" when the game does not
    name the killer."""
    if event.KillerName:
        return f"Destroyed by {event.KillerName}"
    return "Destroyed"


def _details_resurrect(event: ResurrectEvent) -> str:
    """Like "<rebuy option> · 1 284 CR"."""
    return f"{event.Option} · {format_thousands(event.Cost)} CR"


# To add a new event: write a _details_* function and one line here,
# plus one line in _CATEGORIES.
_DETAILS_BUILDERS: dict[type, Callable] = {
    FSDJumpEvent: _details_fsd_jump,
    StartJumpEvent: _details_start_jump,
    FSDTargetEvent: _details_fsd_target,
    DockedEvent: _details_docked,
    UndockedEvent: _details_undocked,
    DockingRequestedEvent: _details_docking_requested,
    DockingGrantedEvent: _details_docking_granted,
    DockingDeniedEvent: _details_docking_denied,
    DockingCancelledEvent: _details_docking_cancelled,
    DockingTimeoutEvent: _details_docking_timeout,
    LocationEvent: _details_location,
    SupercruiseEntryEvent: _details_supercruise_entry,
    SupercruiseExitEvent: _details_supercruise_exit,
    SupercruiseDestinationDropEvent: _details_supercruise_destination_drop,
    ApproachBodyEvent: _details_approach_body,
    LeaveBodyEvent: _details_leave_body,
    ApproachSettlementEvent: _details_approach_settlement,
    FuelScoopEvent: _details_fuel_scoop,
    RefuelAllEvent: _details_refuel_all,
    ReservoirReplenishedEvent: _details_reservoir_replenished,
    LoadoutEvent: _details_loadout,
    RepairEvent: _details_repair,
    RepairAllEvent: _details_repair,
    LoadedGameEvent: _details_loaded_game,
    CommanderEvent: _details_commander,
    RankEvent: _details_rank,
    PromotionEvent: _details_promotion,
    ReputationEvent: _details_reputation,
    DiedEvent: _details_died,
    ResurrectEvent: _details_resurrect,
}

_CATEGORIES: dict[type, str] = {
    # NAV - movement, navigation, docking
    FSDJumpEvent: CATEGORY_NAV,
    StartJumpEvent: CATEGORY_NAV,
    FSDTargetEvent: CATEGORY_NAV,
    DockedEvent: CATEGORY_NAV,
    UndockedEvent: CATEGORY_NAV,
    DockingRequestedEvent: CATEGORY_NAV,
    DockingGrantedEvent: CATEGORY_NAV,
    DockingDeniedEvent: CATEGORY_NAV,
    DockingCancelledEvent: CATEGORY_NAV,
    DockingTimeoutEvent: CATEGORY_NAV,
    LocationEvent: CATEGORY_NAV,
    SupercruiseEntryEvent: CATEGORY_NAV,
    SupercruiseExitEvent: CATEGORY_NAV,
    SupercruiseDestinationDropEvent: CATEGORY_NAV,
    ApproachBodyEvent: CATEGORY_NAV,
    LeaveBodyEvent: CATEGORY_NAV,
    ApproachSettlementEvent: CATEGORY_NAV,
    # COMBAT - death and rebuy
    DiedEvent: CATEGORY_COMBAT,
    ResurrectEvent: CATEGORY_COMBAT,
    # OTHER - fuel and outfitting
    FuelScoopEvent: CATEGORY_OTHER,
    RefuelAllEvent: CATEGORY_OTHER,
    ReservoirReplenishedEvent: CATEGORY_OTHER,
    LoadoutEvent: CATEGORY_OTHER,
    RepairEvent: CATEGORY_OTHER,
    RepairAllEvent: CATEGORY_OTHER,
    # OTHER - pilot account and session
    LoadedGameEvent: CATEGORY_OTHER,
    CommanderEvent: CATEGORY_OTHER,
    RankEvent: CATEGORY_OTHER,
    PromotionEvent: CATEGORY_OTHER,
    ReputationEvent: CATEGORY_OTHER,
    UnknownCheckedEvent: CATEGORY_OTHER,
}


@dataclass(slots=True)
class JournalLogViewModel:
    timestamp: datetime
    event: str
    system: str
    details: str
    category: str

    @classmethod
    def from_event(cls, event: GameEvent) -> "JournalLogViewModel":
        """One ship log row for any journal event. The DETAILS text comes from
        the event's _details_* builder, or is empty when the event has none.
        The category comes from _CATEGORIES, unknown event types fall into
        CATEGORY_OTHER. Never raises for an unknown event type."""
        build_details = _DETAILS_BUILDERS.get(type(event))
        return cls(
            timestamp=event.timestamp,
            event=event.event,
            system=read_system_name(event),
            details=build_details(event) if build_details else "",
            category=_CATEGORIES.get(type(event), CATEGORY_OTHER),
        )
