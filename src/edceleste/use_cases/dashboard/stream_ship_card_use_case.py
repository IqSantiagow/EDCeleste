from typing import AsyncGenerator

from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.ui.screens.dashboard.view_models.ship_card_view_model import (
    ShipCardViewModel,
)


class StreamShipCardUseCase:
    def __init__(self, game_state_protocol: GameStateProtocol):
        self.game_state_protocol = game_state_protocol

    async def __call__(self) -> AsyncGenerator[ShipCardViewModel, None]:
        """Never ends. Turns every ship card snapshot into the SHIP card: texts
        ready to draw. The current card comes at once, then a new one after a
        live Loadout, Repair, RepairAll, ModulesInfo.json or Cargo.json, and
        once when a startup loading ends.

        Without a Loadout the card has a NO DATA message instead of modules,
        without Cargo.json a NO DATA message instead of cargo. A module that
        outfitting.csv does not have still gets a row, with "-" as its class."""
        async for snapshot in self.game_state_protocol.stream_ship_card():
            yield ShipCardViewModel.from_snapshot(snapshot)
