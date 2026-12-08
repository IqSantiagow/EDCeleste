from datetime import datetime
from enum import IntFlag, StrEnum
from typing import Literal, Optional

from pydantic import Field

from edceleste.services.models.game_models import (
    FactionModel,
    BaseFactionModel,
    StationEconomyModel,
)
from edceleste.services.models.pydantic_base_models import IgnoreExtraFieldsModel


class GameEvent(IgnoreExtraFieldsModel):
    timestamp: datetime
    event: str
    # True for what the game had already written when the app started. Such an
    # event only builds the game state: no reaction, no LLM request, nothing in
    # the live journal log. The watcher sets it, it is never read from a file,
    # and exclude=True keeps it out of every JSON dump (e.g. the LLM prompt).
    is_startup_loading: bool = Field(default=False, exclude=True)


class LoadedGameEvent(GameEvent):
    event: Literal["LoadGame"]
    Commander: str
    FID: str
    Horizons: bool
    Odyssey: bool
    Ship: str
    Ship_Localised: Optional[str] = None
    ShipID: int
    StartLanded: Optional[bool] = None
    StartDead: Optional[bool] = None
    GameMode: str
    Group: Optional[str] = None
    Credits: int
    Loan: int
    ShipName: str
    ShipIdent: str
    FuelLevel: float
    FuelCapacity: float


class LoadoutFuelCapacityModel(IgnoreExtraFieldsModel):
    Main: float
    Reserve: float


class LoadoutEngineeringModel(IgnoreExtraFieldsModel):
    # The internal name, like "FSD_LongRange".
    BlueprintName: str
    Level: int
    # Only when an experimental effect is applied.
    ExperimentalEffect_Localised: Optional[str] = None


class LoadoutModuleModel(IgnoreExtraFieldsModel):
    Slot: str
    Item: str
    On: bool
    Priority: int
    Health: float = 1.0
    Engineering: Optional[LoadoutEngineeringModel] = None


class LoadoutEvent(GameEvent):
    event: Literal["Loadout"]
    Ship: str
    ShipID: int
    ShipName: str
    ShipIdent: str
    HullValue: int = 0
    ModulesValue: int = 0
    HullHealth: float = 1.0
    UnladenMass: float
    CargoCapacity: int
    MaxJumpRange: float
    FuelCapacity: LoadoutFuelCapacityModel
    Rebuy: int
    Modules: list[LoadoutModuleModel] = []


class RepairEvent(GameEvent):
    event: Literal["Repair"]
    # What was repaired: module names like "$modularcargobaydoor_name;", or
    # words like "Hull" and "Wear". The game writes Item or Items.
    Item: str = ""
    Items: list[str] = []
    Cost: int = 0


class RepairAllEvent(GameEvent):
    event: Literal["RepairAll"]
    Cost: int = 0


class FSDJumpEvent(GameEvent):
    event: Literal["FSDJump"]
    StarSystem: str
    SystemAddress: int
    StarPos: list[float]
    SystemAllegiance: str
    SystemEconomy_Localised: str
    SystemSecondEconomy_Localised: str
    SystemGovernment_Localised: str
    SystemSecurity_Localised: str
    Population: int
    JumpDist: float
    FuelUsed: float
    FuelLevel: float
    Factions: list[FactionModel] = []
    SystemFaction: Optional[BaseFactionModel] = None


class DockedEvent(GameEvent):
    event: Literal["Docked"]
    StarSystem: str
    StationName: str
    StationType: str
    SystemAddress: int
    MarketID: int
    StationFaction: BaseFactionModel
    StationGovernment_Localised: str
    StationAllegiance: Optional[str] = None
    StationServices: list[str]
    StationEconomy_Localised: str
    StationEconomies: list[StationEconomyModel]
    DistFromStarLS: float


class UndockedEvent(GameEvent):
    event: Literal["Undocked"]
    StationName: str


class FuelScoopEvent(GameEvent):
    event: Literal["FuelScoop"]
    Scooped: float
    Total: float


class DockingRequestedEvent(GameEvent):
    event: Literal["DockingRequested"]
    StationName: str
    StationType: str
    MarketID: int


class DockingGrantedEvent(GameEvent):
    event: Literal["DockingGranted"]
    StationName: str
    StationType: str
    MarketID: int
    LandingPad: int


class DockingDeniedEvent(GameEvent):
    event: Literal["DockingDenied"]
    StationName: str
    StationType: str
    MarketID: int
    # The journal docs list NoSpace, TooLarge, Hostile, Offences, Distance,
    # ActiveFighter and NoReason, but say "include", so it stays a plain string.
    Reason: str


class DockingCancelledEvent(GameEvent):
    event: Literal["DockingCancelled"]
    StationName: str
    StationType: str
    MarketID: int


class DockingTimeoutEvent(GameEvent):
    event: Literal["DockingTimeout"]
    StationName: str
    StationType: str
    MarketID: int


class StartJumpEvent(GameEvent):
    event: Literal["StartJump"]
    JumpType: str
    Taxi: bool
    # StarSystem/SystemAddress are only present for the "Hyperspace" variant;
    # the "Supercruise" variant omits them, so both must be optional.
    StarSystem: Optional[str] = None
    SystemAddress: Optional[int] = None
    StarClass: Optional[str] = None


class FSDTargetEvent(GameEvent):
    event: Literal["FSDTarget"]
    Name: str
    SystemAddress: int
    StarClass: str
    RemainingJumpsInRoute: int


class LocationEvent(GameEvent):
    event: Literal["Location"]
    StarSystem: str
    SystemAddress: int
    StarPos: list[float]
    # Some docked Location lines of the game come without it.
    DistFromStarLS: Optional[float] = None
    Docked: bool
    StationName: Optional[str] = None
    StationType: Optional[str] = None
    MarketID: Optional[int] = None
    StationFaction: Optional[BaseFactionModel] = None
    StationGovernment_Localised: Optional[str] = None
    StationAllegiance: Optional[str] = None
    StationServices: list[str] = []
    StationEconomy_Localised: Optional[str] = None
    StationEconomies: list[StationEconomyModel] = []
    SystemAllegiance: Optional[str] = None
    SystemEconomy_Localised: Optional[str] = None
    SystemSecondEconomy_Localised: Optional[str] = None
    SystemGovernment_Localised: Optional[str] = None
    SystemSecurity_Localised: Optional[str] = None
    Population: Optional[int] = None
    Body: Optional[str] = None
    BodyID: Optional[int] = None
    BodyType: Optional[str] = None
    ControllingPower: Optional[str] = None
    Powers: list[str] = []
    PowerplayState: Optional[str] = None
    Factions: list[FactionModel] = []
    SystemFaction: Optional[BaseFactionModel] = None


class SupercruiseEntryEvent(GameEvent):
    event: Literal["SupercruiseEntry"]
    StarSystem: str
    SystemAddress: int


class SupercruiseExitEvent(GameEvent):
    event: Literal["SupercruiseExit"]
    StarSystem: str
    SystemAddress: int
    Body: str
    BodyID: int
    BodyType: str


class SupercruiseDestinationDropEvent(GameEvent):
    event: Literal["SupercruiseDestinationDrop"]
    Type: str
    Type_Localised: Optional[str] = None
    Threat: int
    MarketID: Optional[int] = None


class ApproachBodyEvent(GameEvent):
    event: Literal["ApproachBody"]
    StarSystem: str
    SystemAddress: int
    Body: str
    BodyID: int


class LeaveBodyEvent(GameEvent):
    event: Literal["LeaveBody"]
    StarSystem: str
    SystemAddress: int
    Body: str
    BodyID: int


class ApproachSettlementEvent(GameEvent):
    event: Literal["ApproachSettlement"]
    Name: str
    SystemAddress: int
    BodyID: Optional[int] = None
    BodyName: Optional[str] = None
    Latitude: Optional[float] = None
    Longitude: Optional[float] = None


class ReservoirReplenishedEvent(GameEvent):
    event: Literal["ReservoirReplenished"]
    FuelMain: float
    FuelReservoir: float


class RefuelAllEvent(GameEvent):
    event: Literal["RefuelAll"]
    Cost: int
    Amount: float


class CommanderEvent(GameEvent):
    event: Literal["Commander"]
    FID: str
    Name: str


class RankEvent(GameEvent):
    event: Literal["Rank"]
    Combat: int = 0
    Trade: int = 0
    Explore: int = 0
    Soldier: int = 0
    Exobiologist: int = 0
    Empire: int = 0
    Federation: int = 0
    CQC: int = 0


class PromotionEvent(GameEvent):
    event: Literal["Promotion"]
    # A Promotion event carries only the rank(s) that changed, so every
    # field is optional.
    Combat: Optional[int] = None
    Trade: Optional[int] = None
    Explore: Optional[int] = None
    Soldier: Optional[int] = None
    Exobiologist: Optional[int] = None
    Empire: Optional[int] = None
    Federation: Optional[int] = None
    CQC: Optional[int] = None


class ReputationEvent(GameEvent):
    event: Literal["Reputation"]
    Empire: float = 0.0
    Federation: float = 0.0
    Independent: float = 0.0
    Alliance: float = 0.0


class DiedEvent(GameEvent):
    event: Literal["Died"]
    KillerName: Optional[str] = None
    KillerShip: Optional[str] = None
    KillerRank: Optional[str] = None


class ResurrectEvent(GameEvent):
    event: Literal["Resurrect"]
    Option: str
    Cost: int
    Bankrupt: bool


class StatusFlags(IntFlag):
    Docked = 1
    Landed = 2
    LandingGearDown = 4
    ShieldsUp = 8
    Supercruise = 16
    FlightAssistOff = 32
    HardpointsDeployed = 64
    InWing = 128
    LightsOn = 256
    CargoScoopDeployed = 512
    SilentRunning = 1024
    ScoopingFuel = 2048
    SrvHandbrake = 4096
    SrvUsingTurret = 8192
    SrvTurretRetracted = 16384
    SrvDriveAssist = 32768
    FsdMassLocked = 65536
    FsdCharging = 131072
    FsdCooldown = 262144
    LowFuel = 524288
    Overheating = 1048576
    HasLatLong = 2097152
    IsInDanger = 4194304
    BeingInterdicted = 8388608
    InMainShip = 16777216
    InFighter = 33554432
    InSRV = 67108864
    HudInAnalysisMode = 134217728
    NightVision = 268435456
    AltitudeFromAverageRadius = 536870912
    FsdJump = 1073741824
    SrvHighBeam = 2147483648


class GameScreen(StrEnum):
    UNKNOWN = "unknown"
    COCKPIT = "cockpit"
    RIGHT_PANEL = "right panel"
    LEFT_PANEL = "left panel"
    COMMS_PANEL = "comms panel"
    ROLE_PANEL = "role panel"
    STATION_SERVICES = "station services"
    GALAXY_MAP = "galaxy map"
    SYSTEM_MAP = "system map"
    ORRERY = "orrery"
    FSS = "fss"
    SAA = "saa"
    CODEX = "codex"


# The numbers the game writes as GuiFocus in Status.json (Journal manual).
GAME_SCREEN_BY_GUI_FOCUS: dict[int | None, GameScreen] = {
    0: GameScreen.COCKPIT,
    1: GameScreen.RIGHT_PANEL,
    2: GameScreen.LEFT_PANEL,
    3: GameScreen.COMMS_PANEL,
    4: GameScreen.ROLE_PANEL,
    5: GameScreen.STATION_SERVICES,
    6: GameScreen.GALAXY_MAP,
    7: GameScreen.SYSTEM_MAP,
    8: GameScreen.ORRERY,
    9: GameScreen.FSS,
    10: GameScreen.SAA,
    11: GameScreen.CODEX,
}


class StatusFlags2(IntFlag):
    OnFoot = 1
    InTaxi = 2
    InMulticrew = 4
    OnFootInStation = 8
    OnFootOnPlanet = 16
    AimDownSight = 32
    LowOxygen = 64
    LowHealth = 128
    Cold = 256
    Hot = 512
    VeryCold = 1024
    VeryHot = 2048
    GlideMode = 4096
    OnFootInHangar = 8192
    OnFootSocialSpace = 16384
    OnFootExterior = 32768
    BreathableAtmosphere = 65536
    TelepresenceMulticrew = 131072
    PhysicalMulticrew = 262144
    FsdHyperdriveCharging = 524288
    SupercruiseOverdriveActive = 1048576
    SupercruiseAssistActive = 2097152


class NonJournalFileEvent:
    """Marker for events that never came from the journal log file (e.g.
    Status.json is polled separately, not read from a Journal*.log line).
    GameStateService checks for this marker to keep such events out of the
    live journal event stream shown on the frontend."""


class StatusFuelModel(IgnoreExtraFieldsModel):
    FuelMain: float
    FuelReservoir: float


class StatusEvent(GameEvent, NonJournalFileEvent):
    event: Literal["Status"]
    Flags: int = 0
    Flags2: int = 0
    GuiFocus: Optional[int] = None
    Pips: list[int] = []
    Cargo: Optional[float] = None
    LegalState: Optional[str] = None
    Fuel: Optional[StatusFuelModel] = None


class MarketItemModel(IgnoreExtraFieldsModel):
    Name: str
    Name_Localised: Optional[str] = None
    Category: str
    Category_Localised: Optional[str] = None
    BuyPrice: int = 0
    SellPrice: int = 0
    MeanPrice: int = 0
    StockBracket: int = 0
    DemandBracket: int = 0
    Stock: int = 0
    Demand: int = 0
    Rare: bool = False


class MarketEvent(GameEvent, NonJournalFileEvent):
    event: Literal["Market"]
    MarketID: int
    StationName: str
    StarSystem: str
    Items: list[MarketItemModel] = []


class NavRouteSystemModel(IgnoreExtraFieldsModel):
    StarSystem: str
    SystemAddress: int
    StarPos: list[float]
    StarClass: str


class NavRouteEvent(GameEvent, NonJournalFileEvent):
    # NavRoute.json says "NavRoute" while a route is plotted and
    # "NavRouteClear" (with an empty Route) after the pilot clears it. The first
    # system of the route is the system where the route was plotted.
    event: Literal["NavRoute", "NavRouteClear"]
    Route: list[NavRouteSystemModel] = []


class CargoItemModel(IgnoreExtraFieldsModel):
    Name: str
    Name_Localised: Optional[str] = None
    Count: int
    # How many of Count are stolen.
    Stolen: int = 0
    # Only for cargo that belongs to a mission.
    MissionID: Optional[int] = None


class CargoEvent(GameEvent, NonJournalFileEvent):
    event: Literal["Cargo"]
    Vessel: str
    Count: int
    Inventory: list[CargoItemModel] = []


class ModuleInfoItemModel(IgnoreExtraFieldsModel):
    Slot: str
    Item: str
    Power: float = 0.0
    # The game leaves the priority out for modules that draw no power.
    Priority: Optional[int] = None


class ModuleInfoEvent(GameEvent, NonJournalFileEvent):
    # The file is called ModulesInfo.json, but the event inside is "ModuleInfo".
    event: Literal["ModuleInfo"]
    Modules: list[ModuleInfoItemModel] = []


class UnknownCheckedEvent(GameEvent):
    event: str
