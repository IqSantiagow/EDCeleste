from typing import AsyncGenerator

from edceleste.protocols.game_state_protocol import GameStateProtocol
from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    SystemFactionsViewModel,
)


class StreamSystemFactionsUseCase:
    def __init__(self, game_state_protocol: GameStateProtocol):
        self.game_state_protocol = game_state_protocol

    async def __call__(self) -> AsyncGenerator[SystemFactionsViewModel, None]:
        """Never ends. Turns every system factions snapshot into the SYS card:
        texts ready to draw, the factions sorted by influence. The current card
        comes at once, then a new one after a live FSDJump or Location, and once
        when a startup loading ends. A card without rows has a message instead:
        the system is not known yet, or it has no factions."""
        async for snapshot in self.game_state_protocol.stream_system_factions():
            yield SystemFactionsViewModel.from_snapshot(snapshot)
