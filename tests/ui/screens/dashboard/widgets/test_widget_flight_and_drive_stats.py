import asyncio
import unittest

from textual.app import App, ComposeResult
from textual.widgets import Digits

from edceleste.ui.screens.dashboard.view_models.game_stats_view_model import (
    FlightAndDriveViewModel,
)
from edceleste.ui.screens.dashboard.widgets.stats import widget_flight_and_drive_stats
from edceleste.ui.screens.dashboard.widgets.stats.widget_flight_and_drive_stats import (
    WidgetFlightAndDriveStats,
)


WIDGET_LOGGER_NAME = widget_flight_and_drive_stats.__name__


def make_flight_and_drive_stats(fuel: float) -> FlightAndDriveViewModel:
    """Flight stats with only the fuel filled, the rest is empty."""
    return FlightAndDriveViewModel(
        fuel=fuel,
        fuel_capacity=32.0,
        is_scooping=False,
        fuel_reservoir=0.0,
        jump_range=0.0,
        fsd_module="",
    )


class FakeDashboardRepository:
    """Gives the widget the stats that the test puts into `stats_queue`."""

    def __init__(self) -> None:
        self.stats_queue: asyncio.Queue[FlightAndDriveViewModel] = asyncio.Queue()

    async def stream_flight_and_drive_stats(self):
        while True:
            yield await self.stats_queue.get()


class FlightAndDriveStatsApp(App):
    """Shows only the FLIGHT & DRIVE card."""

    def __init__(self, repository: FakeDashboardRepository) -> None:
        super().__init__()
        self.repository = repository

    def compose(self) -> ComposeResult:
        yield WidgetFlightAndDriveStats(self.repository)


class WidgetFlightAndDriveStatsTest(unittest.IsolatedAsyncioTestCase):
    async def test_stats_arriving_after_the_card_is_gone_do_not_crash_the_app(
        self,
    ) -> None:
        repository = FakeDashboardRepository()
        app = FlightAndDriveStatsApp(repository)

        async with app.run_test() as pilot:
            await repository.stats_queue.put(make_flight_and_drive_stats(16.0))
            await pilot.pause(0.2)

            card = app.query_one(WidgetFlightAndDriveStats)
            for digits in card.query(Digits):
                await digits.remove()
            with self.assertLogs(WIDGET_LOGGER_NAME, level="WARNING") as logs:
                await repository.stats_queue.put(make_flight_and_drive_stats(8.0))
                await pilot.pause(0.2)

            self.assertTrue(app.is_running)
            self.assertIsNone(app._exception)
            self.assertIn("FLIGHT & DRIVE card is gone", logs.output[0])
