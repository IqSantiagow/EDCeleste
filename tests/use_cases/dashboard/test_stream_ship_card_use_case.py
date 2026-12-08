import unittest

from edceleste.use_cases.dashboard.stream_ship_card_use_case import (
    StreamShipCardUseCase,
)
from tests.use_cases.dashboard.game_stats_fixtures import (
    FakeGameStateProtocol,
    make_ship_card_snapshot,
)


class StreamShipCardUseCaseTest(unittest.IsolatedAsyncioTestCase):
    async def test_turns_every_snapshot_into_a_card(self):
        use_case = StreamShipCardUseCase(
            FakeGameStateProtocol(
                ship_card_snapshots=[
                    make_ship_card_snapshot(is_loadout_known=False),
                    make_ship_card_snapshot(rebuy_cost=46327),
                ]
            )
        )

        first_card, second_card = [card async for card in use_case()]

        self.assertEqual(first_card.loadout_message, "NO DATA")
        self.assertEqual(second_card.loadout_message, "")
        self.assertEqual(second_card.rebuy_text, "46 327 CR")
