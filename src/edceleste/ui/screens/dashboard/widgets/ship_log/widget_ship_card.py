from dependency_injector.wiring import Provide, inject
from textual import work
from textual.app import ComposeResult
from textual.containers import HorizontalGroup, Vertical
from textual.widgets import DataTable, Label, TabbedContent, TabPane

from edceleste.containers.main_container import Container
from edceleste.ui.screens.dashboard.ed_dashboard_repository import EdDashboardRepository
from edceleste.ui.screens.dashboard.view_models.ship_card_view_model import (
    ShipCardViewModel,
)
from edceleste.ui.screens.dashboard.widgets.stats.widget_stat_bar import (
    FULL_PERCENT,
    ThickBarRenderable,
    ThickProgressBar,
)

HEADER_ID = "ship-card-header"
LOADOUT_MESSAGE_ID = "ship-card-loadout-message"
LOADOUT_TABLE_ID = "ship-card-loadout-table"
TOTALS_ID = "ship-card-totals"
CARGO_MESSAGE_ID = "ship-card-cargo-message"
CARGO_TABLE_ID = "ship-card-cargo-table"
HOLD_ID = "ship-card-hold"
HOLD_TEXT_ID = "ship-card-hold-text"
LOADOUT_SUB_TAB_ID = "ship-sub-tab-loadout"
CARGO_SUB_TAB_ID = "ship-sub-tab-cargo"
HEALTH_BAR_WIDTH = 8

# (title, tab id) of the sub-tabs without content yet.
EMPTY_SUB_TABS = (
    ("LOCKER", "ship-sub-tab-locker"),
    ("STORED", "ship-sub-tab-stored"),
)

# (heading, width)
LOADOUT_COLUMNS = (
    ("SLOT", 19),
    ("MODULE", 34),
    ("CLS", 3),
    ("PWR", 6),
    ("HEALTH", HEALTH_BAR_WIDTH),
    ("", 4),
    ("BLUEPRINT", 28),
    ("EXPERIMENTAL", 22),
)
CARGO_COLUMNS = (("COMMODITY", 36), ("AMOUNT", 14), ("NOTE", 30))


class WidgetShipCard(Vertical):
    """The expanded SHIP card. The rail has its own WidgetShipCardSummary."""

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
        with TabbedContent(initial=LOADOUT_SUB_TAB_ID):
            with TabPane("LOADOUT", id=LOADOUT_SUB_TAB_ID):
                yield Label("", id=LOADOUT_MESSAGE_ID, classes="ship-log-no-data")
                # The health bar keeps its colour on the selected row.
                yield DataTable(
                    id=LOADOUT_TABLE_ID,
                    cursor_type="row",
                    zebra_stripes=True,
                    cursor_foreground_priority="renderable",
                )
                yield Label("", id=TOTALS_ID)
            with TabPane("CARGO", id=CARGO_SUB_TAB_ID):
                yield Label("", id=CARGO_MESSAGE_ID, classes="ship-log-no-data")
                yield DataTable(
                    id=CARGO_TABLE_ID, cursor_type="row", zebra_stripes=True
                )
                with HorizontalGroup(id=HOLD_ID):
                    yield Label("HOLD", classes="ship-card-hold-label")
                    yield ThickProgressBar(
                        total=FULL_PERCENT, show_eta=False, show_percentage=False
                    )
                    yield Label("", id=HOLD_TEXT_ID)
            for tab_title, tab_id in EMPTY_SUB_TABS:
                with TabPane(tab_title, id=tab_id):
                    yield Label("NO DATA", classes="ship-log-no-data")

    def on_mount(self) -> None:
        for table_id, columns in (
            (LOADOUT_TABLE_ID, LOADOUT_COLUMNS),
            (CARGO_TABLE_ID, CARGO_COLUMNS),
        ):
            table = self.query_one(f"#{table_id}", DataTable)
            for column_heading, column_width in columns:
                table.add_column(column_heading, width=column_width)
        self.stream_ship_card()

    @work
    async def stream_ship_card(self) -> None:
        """Textual worker that runs as long as the widget lives. Every new
        SHIP card from the repository is drawn at once by show_ship_card()."""
        async for card in self.ed_dashboard_repository.stream_ship_card():
            self.show_ship_card(card)

    def show_ship_card(self, card: ShipCardViewModel) -> None:
        """Replaces the header, the rows of both tables, the totals line and
        the hold bar. A table with a message shows only the message."""
        self.query_one(f"#{HEADER_ID}", Label).update(card.header)
        self.show_loadout(card)
        self.show_cargo(card)

    def show_loadout(self, card: ShipCardViewModel) -> None:
        """Replaces all module rows and the totals line, which is hidden next to
        a message. The health bar is in the success colour at full health and in
        the warning colour below it."""
        self.show_message_or_table(
            LOADOUT_MESSAGE_ID, LOADOUT_TABLE_ID, card.loadout_message
        )
        table = self.query_one(f"#{LOADOUT_TABLE_ID}", DataTable)
        table.clear()
        theme_colours = self.app.theme_variables
        for row in card.rows:
            health_bar = ThickBarRenderable(
                highlight_range=(0, HEALTH_BAR_WIDTH * row.health_fraction),
                highlight_style=theme_colours[
                    "warning" if row.is_damaged else "success"
                ],
                background_style=theme_colours["surface"],
                width=HEALTH_BAR_WIDTH,
            )
            table.add_row(
                row.slot,
                row.name_with_mount,
                row.size_and_rating,
                row.power,
                health_bar,
                row.health_text,
                row.blueprint,
                row.experimental_effect,
            )

        totals = self.query_one(f"#{TOTALS_ID}", Label)
        totals.display = not card.loadout_message
        totals.update(
            f"POWER {card.power_text}     MAX JUMP {card.max_jump_text}     "
            f"UNLADEN {card.unladen_mass_text}     REBUY {card.rebuy_text}"
        )

    def show_cargo(self, card: ShipCardViewModel) -> None:
        """Replaces all cargo rows and the line of the hold under them. The
        line is hidden while the cargo is unknown."""
        self.show_message_or_table(CARGO_MESSAGE_ID, CARGO_TABLE_ID, card.cargo_message)
        table = self.query_one(f"#{CARGO_TABLE_ID}", DataTable)
        table.clear()
        for row in card.cargo_rows:
            table.add_row(row.commodity, row.amount, row.note)

        hold = self.query_one(f"#{HOLD_ID}")
        hold.display = card.is_cargo_known
        hold.query_one(ThickProgressBar).update(progress=card.cargo_percent)
        self.query_one(f"#{HOLD_TEXT_ID}", Label).update(
            f"{card.cargo_text}     {card.free_cargo_text}"
        )

    def show_message_or_table(
        self, message_id: str, table_id: str, message: str
    ) -> None:
        """A non-empty message is shown and the table hidden, an empty one the
        other way round."""
        message_label = self.query_one(f"#{message_id}", Label)
        message_label.update(message)
        message_label.display = bool(message)
        self.query_one(f"#{table_id}", DataTable).display = not message
