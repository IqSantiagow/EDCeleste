import asyncio
import unittest

from textual.app import App, ComposeResult
from textual.widget import Widget
from textual.widgets import DataTable, Label

from edceleste.ui.screens.dashboard.view_models.ship_card_view_model import (
    ShipCardViewModel,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_card import (
    HOLD_ID,
    LOADOUT_TABLE_ID,
    WidgetShipCard,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_card_summary import (
    DAMAGED_ID,
    WidgetDamagedModule,
    WidgetShipCardSummary,
)
from tests.use_cases.dashboard.game_stats_fixtures import (
    make_loadout_module,
    make_ship_card_snapshot,
)


class FakeDashboardRepository:
    """Gives the card every view model the test puts into the queue."""

    def __init__(self) -> None:
        self.cards: asyncio.Queue[ShipCardViewModel] = asyncio.Queue()

    async def stream_ship_card(self):
        while True:
            yield await self.cards.get()


class CardApp(App):
    """Shows one SHIP card widget and nothing else."""

    def __init__(self, card_widget: Widget) -> None:
        super().__init__()
        self.card_widget = card_widget

    def compose(self) -> ComposeResult:
        yield self.card_widget


def make_card_with_modules(*modules) -> ShipCardViewModel:
    return ShipCardViewModel.from_snapshot(make_ship_card_snapshot(modules=modules))


class WidgetShipCardTest(unittest.IsolatedAsyncioTestCase):
    async def test_new_card_replaces_the_old_rows(self):
        repository = FakeDashboardRepository()
        card_widget = WidgetShipCard(ed_dashboard_repository=repository)  # type: ignore
        async with CardApp(card_widget).run_test(size=(200, 50)) as pilot:
            repository.cards.put_nowait(
                make_card_with_modules(
                    make_loadout_module("CargoHatch", "modularcargobaydoor"),
                    make_loadout_module("ShipCockpit", "cobramkiii_cockpit"),
                )
            )
            await pilot.pause()
            table = pilot.app.query_one(f"#{LOADOUT_TABLE_ID}", DataTable)
            self.assertEqual(table.row_count, 2)

            repository.cards.put_nowait(
                make_card_with_modules(
                    make_loadout_module("CargoHatch", "modularcargobaydoor")
                )
            )
            await pilot.pause()

            self.assertEqual(table.row_count, 1)

    async def test_hold_line_is_hidden_until_the_cargo_is_known(self):
        repository = FakeDashboardRepository()
        card_widget = WidgetShipCard(ed_dashboard_repository=repository)  # type: ignore
        async with CardApp(card_widget).run_test(size=(200, 50)) as pilot:
            repository.cards.put_nowait(
                ShipCardViewModel.from_snapshot(
                    make_ship_card_snapshot(is_cargo_known=False)
                )
            )
            await pilot.pause()
            hold = pilot.app.query_one(f"#{HOLD_ID}")
            self.assertFalse(hold.display)

            repository.cards.put_nowait(
                ShipCardViewModel.from_snapshot(make_ship_card_snapshot())
            )
            await pilot.pause()

            self.assertTrue(hold.display)


class WidgetShipCardSummaryTest(unittest.IsolatedAsyncioTestCase):
    async def test_summary_lists_a_damaged_module_under_needs_attention(self):
        repository = FakeDashboardRepository()
        summary = WidgetShipCardSummary(ed_dashboard_repository=repository)  # type: ignore
        async with CardApp(summary).run_test(size=(200, 50)) as pilot:
            repository.cards.put_nowait(
                make_card_with_modules(
                    make_loadout_module(
                        "CargoHatch", "modularcargobaydoor", Health=0.5
                    ),
                    make_loadout_module("ShipCockpit", "cobramkiii_cockpit"),
                )
            )
            await pilot.pause()

            damaged = pilot.app.query_one(f"#{DAMAGED_ID}").query(WidgetDamagedModule)

            self.assertEqual(len(damaged), 1)
            texts = [str(label.content) for label in damaged.first().query(Label)]
            self.assertIn("Cargo Hatch", texts)
