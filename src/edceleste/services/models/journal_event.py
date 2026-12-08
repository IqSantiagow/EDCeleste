import logging
from enum import Enum
from typing import Annotated, Union

from pydantic import Discriminator, Tag

from edceleste.services.models.game_events import (
    LoadedGameEvent,
    LoadoutEvent,
    UnknownCheckedEvent,
    StartJumpEvent,
    FSDTargetEvent,
    FSDJumpEvent,
    DockedEvent,
    UndockedEvent,
    FuelScoopEvent,
    DockingRequestedEvent,
    DockingGrantedEvent,
    DockingDeniedEvent,
    DockingCancelledEvent,
    DockingTimeoutEvent,
    LocationEvent,
    SupercruiseEntryEvent,
    SupercruiseExitEvent,
    SupercruiseDestinationDropEvent,
    ApproachBodyEvent,
    LeaveBodyEvent,
    ApproachSettlementEvent,
    ReservoirReplenishedEvent,
    RefuelAllEvent,
    CommanderEvent,
    RankEvent,
    PromotionEvent,
    ReputationEvent,
    DiedEvent,
    ResurrectEvent,
    RepairEvent,
    RepairAllEvent,
)

logger = logging.getLogger(__name__)


class JournalEventType(str, Enum):
    LoadGame = "LoadGame"
    Loadout = "Loadout"
    StartJump = "StartJump"
    FSDTarget = "FSDTarget"
    FSDJump = "FSDJump"
    Docked = "Docked"
    Undocked = "Undocked"
    FuelScoop = "FuelScoop"
    DockingRequested = "DockingRequested"
    DockingGranted = "DockingGranted"
    DockingDenied = "DockingDenied"
    DockingCancelled = "DockingCancelled"
    DockingTimeout = "DockingTimeout"
    Location = "Location"
    SupercruiseEntry = "SupercruiseEntry"
    SupercruiseExit = "SupercruiseExit"
    SupercruiseDestinationDrop = "SupercruiseDestinationDrop"
    ApproachBody = "ApproachBody"
    LeaveBody = "LeaveBody"
    ApproachSettlement = "ApproachSettlement"
    ReservoirReplenished = "ReservoirReplenished"
    RefuelAll = "RefuelAll"
    Commander = "Commander"
    Rank = "Rank"
    Promotion = "Promotion"
    Reputation = "Reputation"
    Died = "Died"
    Resurrect = "Resurrect"
    Repair = "Repair"
    RepairAll = "RepairAll"
    Unknown = "Unknown"


KNOWN_EVENTS: frozenset[JournalEventType] = frozenset(
    event_type
    for event_type in JournalEventType
    if event_type is not JournalEventType.Unknown
)


def event_discriminator(raw: dict) -> JournalEventType:
    """Tells pydantic which model of the JournalEvent union to parse a raw
    journal line into, by its "event" field. A missing or unknown event name
    gives JournalEventType.Unknown, so the line becomes UnknownCheckedEvent
    instead of a validation error."""
    event_name = raw.get("event", "")
    try:
        return JournalEventType(event_name)
    except ValueError:
        logger.debug("Received unknown event with name: %s", event_name)
        return JournalEventType.Unknown


JournalEvent = Annotated[
    Union[
        Annotated[LoadedGameEvent, Tag(JournalEventType.LoadGame)],
        Annotated[LoadoutEvent, Tag(JournalEventType.Loadout)],
        Annotated[StartJumpEvent, Tag(JournalEventType.StartJump)],
        Annotated[FSDTargetEvent, Tag(JournalEventType.FSDTarget)],
        Annotated[FSDJumpEvent, Tag(JournalEventType.FSDJump)],
        Annotated[DockedEvent, Tag(JournalEventType.Docked)],
        Annotated[UndockedEvent, Tag(JournalEventType.Undocked)],
        Annotated[FuelScoopEvent, Tag(JournalEventType.FuelScoop)],
        Annotated[DockingRequestedEvent, Tag(JournalEventType.DockingRequested)],
        Annotated[DockingGrantedEvent, Tag(JournalEventType.DockingGranted)],
        Annotated[DockingDeniedEvent, Tag(JournalEventType.DockingDenied)],
        Annotated[DockingCancelledEvent, Tag(JournalEventType.DockingCancelled)],
        Annotated[DockingTimeoutEvent, Tag(JournalEventType.DockingTimeout)],
        Annotated[LocationEvent, Tag(JournalEventType.Location)],
        Annotated[SupercruiseEntryEvent, Tag(JournalEventType.SupercruiseEntry)],
        Annotated[SupercruiseExitEvent, Tag(JournalEventType.SupercruiseExit)],
        Annotated[
            SupercruiseDestinationDropEvent,
            Tag(JournalEventType.SupercruiseDestinationDrop),
        ],
        Annotated[ApproachBodyEvent, Tag(JournalEventType.ApproachBody)],
        Annotated[LeaveBodyEvent, Tag(JournalEventType.LeaveBody)],
        Annotated[ApproachSettlementEvent, Tag(JournalEventType.ApproachSettlement)],
        Annotated[
            ReservoirReplenishedEvent, Tag(JournalEventType.ReservoirReplenished)
        ],
        Annotated[RefuelAllEvent, Tag(JournalEventType.RefuelAll)],
        Annotated[CommanderEvent, Tag(JournalEventType.Commander)],
        Annotated[RankEvent, Tag(JournalEventType.Rank)],
        Annotated[PromotionEvent, Tag(JournalEventType.Promotion)],
        Annotated[ReputationEvent, Tag(JournalEventType.Reputation)],
        Annotated[DiedEvent, Tag(JournalEventType.Died)],
        Annotated[ResurrectEvent, Tag(JournalEventType.Resurrect)],
        Annotated[RepairEvent, Tag(JournalEventType.Repair)],
        Annotated[RepairAllEvent, Tag(JournalEventType.RepairAll)],
        Annotated[UnknownCheckedEvent, Tag(JournalEventType.Unknown)],
    ],
    Discriminator(event_discriminator),
]
