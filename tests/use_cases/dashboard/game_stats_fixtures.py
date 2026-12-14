"""Shared builders for GameStatsSnapshot based use case tests.

Every stats use case reads one snapshot and maps it to a view model, so the
tests would otherwise repeat the same large snapshot setup over and over.
"""

from collections.abc import AsyncGenerator

from edceleste.services.models.game_events import LoadoutModuleModel
from edceleste.services.models.game_stats import (
    FlightDriveStats,
    GameStatsSnapshot,
    NavigationStats,
    PlayerStats,
    ShipStats,
)
from edceleste.services.models.market_stats import MarketSnapshot
from edceleste.services.models.ship_card import ShipCardSnapshot
from edceleste.services.models.system_factions import SystemFactionsSnapshot


class FakeGameStateProtocol:
    def __init__(
        self,
        game_stats_snapshots=None,
        market_snapshots=None,
        system_snapshots=None,
        ship_card_snapshots=None,
    ):
        self.game_stats_snapshots = game_stats_snapshots or []
        self.market_snapshots = market_snapshots or []
        self.system_snapshots = system_snapshots or []
        self.ship_card_snapshots = ship_card_snapshots or []

    async def stream_game_stats(self) -> AsyncGenerator[GameStatsSnapshot, None]:
        for snapshot in self.game_stats_snapshots:
            yield snapshot

    async def stream_market(self) -> AsyncGenerator[MarketSnapshot, None]:
        for snapshot in self.market_snapshots:
            yield snapshot

    async def stream_system_factions(
        self,
    ) -> AsyncGenerator[SystemFactionsSnapshot, None]:
        for snapshot in self.system_snapshots:
            yield snapshot

    async def stream_ship_card(self) -> AsyncGenerator[ShipCardSnapshot, None]:
        for snapshot in self.ship_card_snapshots:
            yield snapshot


def make_market_snapshot(**overrides) -> MarketSnapshot:
    defaults = dict(
        station_name="Fan Horizons",
        is_docked=True,
        has_commodities_market=True,
        is_market_data_current=True,
        commodities=(),
    )
    defaults.update(overrides)
    return MarketSnapshot(**defaults)  # type: ignore


def make_system_snapshot(**overrides) -> SystemFactionsSnapshot:
    defaults = dict(
        is_system_known=True,
        allegiance="Independent",
        government="Cooperative",
        population=14182335,
        controlling_faction_name="The Winged Hussars",
        factions=(),
    )
    defaults.update(overrides)
    return SystemFactionsSnapshot(**defaults)  # type: ignore


def make_loadout_module(slot: str, item: str, **overrides) -> LoadoutModuleModel:
    fields = dict(Slot=slot, Item=item, On=True, Priority=0, Health=1.0)
    fields.update(overrides)
    return LoadoutModuleModel(**fields)  # type: ignore


def make_ship_card_snapshot(**overrides) -> ShipCardSnapshot:
    defaults = dict(
        is_loadout_known=True,
        ship_type="cobramkiii",
        ship_name="Celeste",
        ship_ident="CE-01",
        modules=(),
        module_power=(),
        unladen_mass=180.7,
        max_jump_range=18.52,
        rebuy_cost=43151,
        is_cargo_known=True,
        cargo=(),
        cargo_capacity=24,
    )
    defaults.update(overrides)
    return ShipCardSnapshot(**defaults)  # type: ignore


def make_player_stats(**overrides) -> PlayerStats:
    defaults = dict(name="TestCommander", ship="Sidewinder", credits=1000000)
    defaults.update(overrides)
    return PlayerStats(**defaults)  # type: ignore


def make_navigation_stats(**overrides) -> NavigationStats:
    defaults = dict(
        current_star_system="Sol",
        system_security_level="High",
        system_allegiance="Federation",
        system_government="Democracy",
        system_economy="Refinery",
        system_second_economy="Industrial",
        system_population=22780919531,
        current_body="Earth",
        is_in_supercruise=False,
        route_next_star_system="Alpha Centauri",
        route_remaining_jumps=3,
        plotted_route_destination="Colonia",
        plotted_route_jumps_left=5,
        is_docked=False,
        is_in_fsd_jump=False,
    )
    defaults.update(overrides)
    return NavigationStats(**defaults)  # type: ignore


def make_flight_drive_stats(**overrides) -> FlightDriveStats:
    defaults = dict(
        fuel_level=12.5,
        fuel_capacity=32.0,
        fuel_reservoir=0.42,
        is_scooping_fuel=False,
        max_jump_range=18.75,
        fsd_module_item="int_hyperdrive_size5_class5",
    )
    defaults.update(overrides)
    return FlightDriveStats(**defaults)  # type: ignore


def make_ship_stats(**overrides) -> ShipStats:
    defaults = dict(
        is_landed=False,
        is_landing_gear_down=False,
        are_hardpoints_deployed=False,
        are_lights_on=False,
        is_cargo_scoop_deployed=False,
        is_flight_assist_off=False,
        is_night_vision_on=False,
        are_shields_up=True,
        pips_system=8,
        pips_engine=4,
        pips_weapons=2,
        cargo_current=16.0,
        cargo_capacity=64,
        legal_status="Clean",
        hull_health=0.87,
        unladen_mass=285.6,
        rebuy_cost=1234567,
        are_all_modules_healthy=True,
    )
    defaults.update(overrides)
    return ShipStats(**defaults)  # type: ignore


def make_game_stats_snapshot(
    player=None, navigation=None, flight_drive=None, ship=None
) -> GameStatsSnapshot:
    return GameStatsSnapshot(
        player=player or make_player_stats(),
        navigation=navigation or make_navigation_stats(),
        flight_drive=flight_drive or make_flight_drive_stats(),
        ship=ship or make_ship_stats(),
    )
