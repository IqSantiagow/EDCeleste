import asyncio
import unittest

from textual.app import App, ComposeResult

from edceleste.ui.screens.dashboard.view_models.game_stats_view_model import (
    ShipStatsViewModel,
)
from edceleste.ui.screens.dashboard.widgets.stats import widget_ship_stats
from edceleste.ui.screens.dashboard.widgets.stats.widget_ship_stats import (
    WidgetShipStats,
)


WIDGET_LOGGER_NAME = widget_ship_stats.__name__


def make_ship_stats(hull_health_fraction: float) -> ShipStatsViewModel:
    """Ship stats with only the hull filled, the rest is empty."""
    return ShipStatsViewModel(
        hull_health_fraction=hull_health_fraction,
        shields_percent=0.0,
        pips=(0, 0, 0),
        gear=False,
        hardpoints=False,
        lights=False,
        shields=False,
        mass=0.0,
        cargo=0.0,
        cargo_capacity=0.0,
        legal_status="",
        rebuy=0.0,
        modules_healthy=True,
        ship_name="",
    )


class FakeDashboardRepository:
    """Gives the widget the stats that the test puts into `stats_queue`."""

    def __init__(self) -> None:
        self.stats_queue: asyncio.Queue[ShipStatsViewModel] = asyncio.Queue()

    async def stream_ship_stats(self):
        while True:
            yield await self.stats_queue.get()


class ShipStatsApp(App):
    """Shows only the SHIP card."""

    def __init__(self, repository: FakeDashboardRepository) -> None:
        super().__init__()
        self.repository = repository

    def compose(self) -> ComposeResult:
        yield WidgetShipStats(self.repository)


class WidgetShipStatsShutdownTest(unittest.IsolatedAsyncioTestCase):
    async def test_stats_arriving_after_the_card_is_gone_do_not_crash_the_app(
        self,
    ) -> None:
        repository = FakeDashboardRepository()
        app = ShipStatsApp(repository)

        async with app.run_test() as pilot:
            await repository.stats_queue.put(make_ship_stats(1.0))
            await pilot.pause(0.2)

            for value_label in app.query(".stat-bar-value"):
                await value_label.remove()
            with self.assertLogs(WIDGET_LOGGER_NAME, level="WARNING") as logs:
                await repository.stats_queue.put(make_ship_stats(0.5))
                await pilot.pause(0.2)

            self.assertTrue(app.is_running)
            self.assertIsNone(app._exception)
            self.assertIn("SHIP card is gone", logs.output[0])
