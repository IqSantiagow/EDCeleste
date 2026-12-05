from dependency_injector.wiring import Provide, inject
from textual import work
from textual.app import ComposeResult
from textual.containers import HorizontalGroup, Vertical, VerticalScroll
from textual.widgets import Label, TabbedContent, TabPane

from edceleste.containers.main_container import Container
from edceleste.ui.screens.dashboard.ed_dashboard_repository import EdDashboardRepository
from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    FactionRowViewModel,
    SystemFactionsViewModel,
)
from edceleste.ui.screens.dashboard.widgets.stats.widget_stat_bar import (
    FULL_PERCENT,
    ThickProgressBar,
)

HEADER_ID = "system-card-header"
MESSAGE_ID = "system-card-message"
TABLE_HEADER_ID = "system-card-table-header"
SCROLL_ID = "system-card-scroll"
FACTIONS_SUB_TAB_ID = "system-sub-tab-factions"

CONTROLLING_MARKER = "★ "
NOT_CONTROLLING_MARKER = "  "

# (title, tab id) of the sub-tabs. Only FACTIONS has content for now.
SYSTEM_CARD_SUB_TABS = (
    ("OVERVIEW", "system-sub-tab-overview"),
    ("BODIES", "system-sub-tab-bodies"),
    ("FACTIONS", FACTIONS_SUB_TAB_ID),
    ("SIGNALS", "system-sub-tab-signals"),
)

# (heading, css class of the column)
FACTION_TABLE_COLUMNS = (
    (NOT_CONTROLLING_MARKER + "FACTION", "faction-name"),
    ("GOVERNMENT", "faction-government"),
    ("ALLEGIANCE", "faction-allegiance"),
    ("INFLUENCE", "faction-influence-heading"),
    ("STATE", "faction-state"),
    ("HAPPINESS", "faction-happiness"),
    ("REP", "faction-reputation"),
)


class WidgetFactionRow(HorizontalGroup):
    def __init__(self, faction: FactionRowViewModel, **kwargs) -> None:
        super().__init__(**kwargs)
        self.faction = faction
        self.set_class(faction.is_controlling, "-controlling")

    def compose(self) -> ComposeResult:
        faction = self.faction
        marker = (
            CONTROLLING_MARKER if faction.is_controlling else NOT_CONTROLLING_MARKER
        )
        yield Label(marker + faction.name, classes="faction-name", markup=False)
        yield Label(faction.government, classes="faction-government", markup=False)
        yield Label(faction.allegiance, classes="faction-allegiance", markup=False)
        # Filled before mounting: a row can be replaced by the next jump before
        # its children are there to be looked up.
        influence_bar = ThickProgressBar(
            total=FULL_PERCENT,
            show_eta=False,
            show_percentage=False,
            classes="faction-influence-bar",
        )
        influence_bar.update(progress=faction.influence_percent)
        yield influence_bar
        yield Label(faction.influence_text, classes="faction-influence")
        yield Label(
            faction.state, classes=f"faction-state {faction.state_role}", markup=False
        )
        yield Label(faction.happiness, classes="faction-happiness", markup=False)
        yield Label(
            faction.reputation, classes=f"faction-reputation {faction.reputation_role}"
        )


class WidgetSystemCard(Vertical):
    @inject
    def __init__(
        self,
        ed_dashboard_repository: EdDashboardRepository = Provide[
            Container.ed_dashboard_repository
        ],
        **kwargs,
    ) -> None:
        """The repository comes from the DI container, because the ship log
        panel creates this widget without arguments."""
        super().__init__(**kwargs)
        self.ed_dashboard_repository = ed_dashboard_repository

    def compose(self) -> ComposeResult:
        yield Label("", id=HEADER_ID, markup=False)
        with TabbedContent(initial=FACTIONS_SUB_TAB_ID):
            for tab_title, tab_id in SYSTEM_CARD_SUB_TABS:
                with TabPane(tab_title, id=tab_id):
                    if tab_id != FACTIONS_SUB_TAB_ID:
                        yield Label("NO DATA", classes="ship-log-no-data")
                        continue
                    yield Label("", id=MESSAGE_ID, classes="ship-log-no-data")
                    with HorizontalGroup(id=TABLE_HEADER_ID):
                        for heading, column_class in FACTION_TABLE_COLUMNS:
                            yield Label(heading, classes=column_class)
                    yield VerticalScroll(id=SCROLL_ID)

    def on_mount(self) -> None:
        self.stream_system_factions()

    @work
    async def stream_system_factions(self) -> None:
        """Textual worker that runs as long as the widget lives. Every new
        SYS card from the repository is drawn at once by show_system_factions()."""
        async for system in self.ed_dashboard_repository.stream_system_factions():
            self.show_system_factions(system)

    def show_system_factions(self, system: SystemFactionsViewModel) -> None:
        """Puts the system header on top. A card with a message (system not
        known, no factions) shows only the message and hides the table. Without
        a message the table is shown. In both cases the old rows are removed
        and one row per faction is mounted, every second one striped."""
        self.query_one(f"#{HEADER_ID}", Label).update(system.header)

        message_label = self.query_one(f"#{MESSAGE_ID}", Label)
        message_label.update(system.message)
        message_label.display = bool(system.message)

        self.query_one(f"#{TABLE_HEADER_ID}").display = not system.message
        scroll = self.query_one(f"#{SCROLL_ID}", VerticalScroll)
        scroll.display = not system.message
        scroll.remove_children()
        scroll.mount_all(
            WidgetFactionRow(faction, classes="zebra-row" if index % 2 else "")
            for index, faction in enumerate(system.rows)
        )
