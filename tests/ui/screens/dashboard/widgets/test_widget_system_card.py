import asyncio
import unittest

from textual.app import App, ComposeResult
from textual.widgets import Label, TabbedContent

from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    SystemFactionsViewModel,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_system_card import (
    FACTIONS_SUB_TAB_ID,
    MESSAGE_ID,
    SCROLL_ID,
    TABLE_HEADER_ID,
    WidgetFactionRow,
    WidgetSystemCard,
)
from tests.projection.test_system_factions_projection import make_faction
from tests.use_cases.dashboard.game_stats_fixtures import make_system_snapshot


class FakeDashboardRepository:
    """Gives the card every view model the test puts into the queue."""

    def __init__(self) -> None:
        self.systems: asyncio.Queue[SystemFactionsViewModel] = asyncio.Queue()

    async def stream_system_factions(self):
        while True:
            yield await self.systems.get()


class CardApp(App):
    """Shows the system card and nothing else."""

    def __init__(self, repository: FakeDashboardRepository) -> None:
        super().__init__()
        self.repository = repository

    def compose(self) -> ComposeResult:
        yield WidgetSystemCard(ed_dashboard_repository=self.repository)  # type: ignore


def make_system_view_model(**overrides) -> SystemFactionsViewModel:
    return SystemFactionsViewModel.from_snapshot(make_system_snapshot(**overrides))


TWO_FACTIONS = (
    make_faction(Name="At War", Influence=0.6, FactionState="War", MyReputation=-5),
    make_faction(Name="Booming", Influence=0.4, FactionState="Boom", MyReputation=5),
)


class WidgetSystemCardTest(unittest.IsolatedAsyncioTestCase):
    async def test_opens_on_the_factions_sub_tab(self):
        async with CardApp(FakeDashboardRepository()).run_test(size=(200, 50)) as pilot:
            await pilot.pause()

            tabs = pilot.app.query_one(TabbedContent)

            self.assertEqual(tabs.active, FACTIONS_SUB_TAB_ID)

    async def test_mounts_a_row_per_faction_with_colour_classes(self):
        repository = FakeDashboardRepository()
        async with CardApp(repository).run_test(size=(200, 50)) as pilot:
            repository.systems.put_nowait(
                make_system_view_model(
                    controlling_faction_name="At War", factions=TWO_FACTIONS
                )
            )
            await pilot.pause()

            at_war, booming = pilot.app.query(WidgetFactionRow)
            self.assertTrue(at_war.has_class("-controlling"))
            self.assertFalse(booming.has_class("-controlling"))
            self.assertTrue(at_war.query_one(".faction-state").has_class("war"))
            self.assertTrue(booming.query_one(".faction-state").has_class("boom"))
            self.assertTrue(
                at_war.query_one(".faction-reputation").has_class("negative")
            )
            self.assertTrue(
                booming.query_one(".faction-reputation").has_class("positive")
            )

    async def test_message_hides_the_table_and_removes_old_rows(self):
        repository = FakeDashboardRepository()
        async with CardApp(repository).run_test(size=(200, 50)) as pilot:
            repository.systems.put_nowait(make_system_view_model(factions=TWO_FACTIONS))
            await pilot.pause()
            self.assertEqual(len(pilot.app.query(WidgetFactionRow)), 2)

            repository.systems.put_nowait(make_system_view_model(factions=()))
            await pilot.pause()

            message = pilot.app.query_one(f"#{MESSAGE_ID}", Label)
            self.assertTrue(message.display)
            self.assertEqual(str(message.render()), "No factions")
            self.assertFalse(pilot.app.query_one(f"#{TABLE_HEADER_ID}").display)
            self.assertFalse(pilot.app.query_one(f"#{SCROLL_ID}").display)
            self.assertEqual(len(pilot.app.query(WidgetFactionRow)), 0)

    async def test_other_sub_tabs_say_no_data(self):
        async with CardApp(FakeDashboardRepository()).run_test(size=(200, 50)) as pilot:
            await pilot.pause()

            for sub_tab_id in (
                "system-sub-tab-overview",
                "system-sub-tab-bodies",
                "system-sub-tab-signals",
            ):
                with self.subTest(sub_tab_id=sub_tab_id):
                    label = pilot.app.query_one(f"#{sub_tab_id} Label", Label)

                    self.assertEqual(str(label.render()), "NO DATA")


if __name__ == "__main__":
    unittest.main()
