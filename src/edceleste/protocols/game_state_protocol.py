from collections.abc import AsyncGenerator
from typing import Protocol

from edceleste.services.models.game_events import GameEvent
from edceleste.services.models.game_stats import GameStatsSnapshot
from edceleste.services.models.market_stats import MarketSnapshot
from edceleste.services.models.ship_card import ShipCardSnapshot
from edceleste.services.models.system_factions import SystemFactionsSnapshot


class GameStateProtocol(Protocol):
    """The five stream_* methods are broadcasts: every call gets its own
    queue, so two widgets can listen at the same time and both get every item.
    A stream never ends by itself. It stops listening when the caller stops
    iterating."""

    def stream_game_stats(
        self,
    ) -> AsyncGenerator[GameStatsSnapshot, None]:
        """Yields the current stats at once, then a fresh snapshot after every
        live side file event (Status.json, Market.json, NavRoute.json,
        Cargo.json, ModulesInfo.json) and once when a startup loading ends. The
        events of the loading itself do not wake it. Live journal lines change
        the stats too, but they show up only with the next side file event; the
        game writes Status.json about every second."""
        ...

    def stream_journal_events(self) -> AsyncGenerator[GameEvent, None]:
        """Yields only live events read from the Journal*.log file, never the
        side file ones (Status.json, Market.json and the others) and none of a
        startup loading. Starts with the next event, nothing from before the
        call is replayed."""
        ...

    def stream_market(self) -> AsyncGenerator[MarketSnapshot, None]:
        """Yields the current station market at once, then a new snapshot after
        a live Market, Docked, Undocked or Location, and once when a startup
        loading ends. Status.json is left out on purpose, so the commodity table
        is not rebuilt every second."""
        ...

    def stream_system_factions(
        self,
    ) -> AsyncGenerator[SystemFactionsSnapshot, None]:
        """Yields the factions of the current system at once, then a new
        snapshot after a live FSDJump or Location, and once when a startup
        loading ends. No other event wakes it. While no system is known yet,
        is_system_known is False. A known system with no factions is
        unpopulated."""
        ...

    def stream_ship_card(self) -> AsyncGenerator[ShipCardSnapshot, None]:
        """Yields the modules and the cargo of the ship at once, then a new
        snapshot after a live Loadout, Repair, RepairAll, ModulesInfo.json or
        Cargo.json, and once when a startup loading ends. No other event wakes
        it. While no Loadout has come, is_loadout_known is False."""
        ...

    def get_game_stats(self) -> GameStatsSnapshot:
        """The current stats right now, from every event processed so far. The
        ship flags are as fresh as the last Status.json update (about one second
        old at most). Nothing is read from the disk. Before the first
        Status.json the flags are all False."""
        ...

    def get_game_state_projection(self) -> str:
        """The game state as text for the LLM prompt, as it was built last:
        after the latest live event or when a startup loading ended (a call does
        not rebuild it). One line per part, always in the order commander,
        location, route, ship, fuel, hull, modules, cargo, market, parts with
        nothing to say left out. No heading in front. An empty string means
        nothing was built yet, e.g. the game is not running or the first startup
        loading still goes on, or that every part had nothing to say."""
        ...
