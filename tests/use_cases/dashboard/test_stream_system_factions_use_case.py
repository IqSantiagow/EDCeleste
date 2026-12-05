import unittest

from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    NO_SYSTEM_MESSAGE,
)
from edceleste.use_cases.dashboard.stream_system_factions_use_case import (
    StreamSystemFactionsUseCase,
)
from tests.projection.test_system_factions_projection import make_faction
from tests.use_cases.dashboard.game_stats_fixtures import (
    FakeGameStateProtocol,
    make_system_snapshot,
)


class TestStreamSystemFactionsUseCase(unittest.IsolatedAsyncioTestCase):
    async def test_turns_every_snapshot_into_a_view_model(self):
        use_case = StreamSystemFactionsUseCase(
            FakeGameStateProtocol(  # type: ignore
                system_snapshots=[
                    make_system_snapshot(is_system_known=False),
                    make_system_snapshot(factions=(make_faction(),)),
                ]
            )
        )

        view_models = [view_model async for view_model in use_case()]

        self.assertEqual(len(view_models), 2)
        self.assertEqual(view_models[0].message, NO_SYSTEM_MESSAGE)
        self.assertEqual(view_models[1].rows[0].name, "The Winged Hussars")


if __name__ == "__main__":
    unittest.main()
