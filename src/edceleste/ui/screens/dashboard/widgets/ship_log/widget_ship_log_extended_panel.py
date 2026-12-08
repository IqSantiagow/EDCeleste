from textual import on
from textual.app import ComposeResult
from textual.containers import HorizontalGroup, VerticalScroll
from textual.widget import Widget
from textual.widgets import Label, Rule, TabbedContent, TabPane

from edceleste.ui.screens.dashboard.view_models.journal_log_view_model import (
    JournalLogViewModel,
    format_thousands,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.ship_log_tabs import (
    SHIP_LOG_TAB_LOG,
    SHIP_LOG_TAB_SHIP,
    SHIP_LOG_TAB_STATION,
    SHIP_LOG_TAB_SYSTEM,
    SHIP_LOG_TABS_CLASS,
    compose_placeholder_tab_panes,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_card import (
    WidgetShipCard,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_station_market import (
    WidgetStationMarket,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_system_card import (
    WidgetSystemCard,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_log_extended_row import (  # noqa: E501
    WidgetShipLogExtendedRow,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_log_filter_bar import (
    FILTER_ALL,
    WidgetShipLogFilterBar,
)
from edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_log_panel import (
    MAX_ROWS,
)

SCROLL_ID = "ship-log-extended-scroll"


class WidgetShipLogExtendedPanel(Widget):
    DEFAULT_CLASSES = "titled-panel"
    BORDER_TITLE = "SHIP LOG"

    def __init__(self, **kwargs) -> None:
        """Starts with no entries, no rows, a zero event counter and the ALL
        filter. `shown_rows` is the panel's own list of the rows on screen,
        oldest first."""
        super().__init__(**kwargs)
        self.entries: list[JournalLogViewModel] = []
        self.shown_rows: list[WidgetShipLogExtendedRow] = []
        self.total_events_count = 0
        self.active_filter = FILTER_ALL

    def compose(self) -> ComposeResult:
        with TabbedContent(initial=SHIP_LOG_TAB_LOG, classes=SHIP_LOG_TABS_CLASS):
            with TabPane("LOG", id=SHIP_LOG_TAB_LOG):
                yield WidgetShipLogFilterBar()
                with HorizontalGroup(classes="ship-log-header-row"):
                    yield Label("TIME", classes="log-time")
                    yield Label(" ", classes="log-marker")
                    yield Label("EVENT", classes="log-event")
                    yield Label("SYSTEM", classes="log-system")
                    yield Label("DETAILS", classes="log-details")
                yield Rule(classes="ship-log-header-divider")
                yield VerticalScroll(id=SCROLL_ID)
            yield from compose_placeholder_tab_panes(
                {
                    SHIP_LOG_TAB_SHIP: WidgetShipCard(),
                    SHIP_LOG_TAB_STATION: WidgetStationMarket(),
                    SHIP_LOG_TAB_SYSTEM: WidgetSystemCard(),
                }
            )

    def on_mount(self) -> None:
        self.call_after_refresh(self.rebuild_rows)

    def add_entry(self, entry: JournalLogViewModel) -> None:
        """Called by the dashboard screen for every new journal event.

        1. Remembers the entry and counts it.
        2. Shows the count as "<n> events this session" in the border subtitle.
        3. Mounts a row only when the entry passes the active filter.
        4. Drops the oldest entry when there are more than MAX_ROWS.
        """
        self.entries.append(entry)
        self.total_events_count += 1
        self.border_subtitle = (
            f"{format_thousands(self.total_events_count)} events this session"
        )
        if self.matches_active_filter(entry):
            self.mount_row(entry)
        self.drop_oldest_entry_over_limit()

    def matches_active_filter(self, entry: JournalLogViewModel) -> bool:
        """The ALL filter lets every entry in, any other filter only entries of
        the same category."""
        return self.active_filter == FILTER_ALL or entry.category == self.active_filter

    def mount_row(self, entry: JournalLogViewModel) -> None:
        """Adds the row at the bottom, remembers it in `shown_rows` and scrolls
        down to it at once. Every second row gets the zebra background, counted
        from the rows already in `shown_rows`."""
        scroll = self.query_one(f"#{SCROLL_ID}", VerticalScroll)
        is_even_row = len(self.shown_rows) % 2 == 0
        row = WidgetShipLogExtendedRow(entry, is_even_row)
        self.shown_rows.append(row)
        scroll.mount(row)
        scroll.scroll_end(animate=False)

    def rebuild_rows(self) -> None:
        """Removes every row and mounts again the remembered entries that pass
        the active filter, oldest first."""
        self.query_one(f"#{SCROLL_ID}", VerticalScroll).remove_children()
        self.shown_rows = []
        for entry in self.entries:
            if self.matches_active_filter(entry):
                self.mount_row(entry)

    def drop_oldest_entry_over_limit(self) -> None:
        """Does nothing up to MAX_ROWS entries. Above it forgets the oldest
        entry and removes the oldest row from `shown_rows`, but only if that
        entry was shown under the active filter. The row is taken from our own
        list, because removing a widget is asynchronous and the screen would
        still return a row that is already being removed. The event counter is
        not lowered."""
        if len(self.entries) <= MAX_ROWS:
            return
        oldest_entry = self.entries.pop(0)
        if self.matches_active_filter(oldest_entry):
            self.shown_rows.pop(0).remove()

    @on(WidgetShipLogFilterBar.FilterSelected)
    def show_only_rows_of_selected_filter(
        self, message: WidgetShipLogFilterBar.FilterSelected
    ) -> None:
        """Runs when the pilot clicks a filter chip. Stores the new filter and
        rebuilds all rows from the remembered entries."""
        self.active_filter = message.filter_value
        self.rebuild_rows()
