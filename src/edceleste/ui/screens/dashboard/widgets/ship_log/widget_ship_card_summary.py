from dependency_injector.wiring import Provide, inject
from textual import work
from textual.app import ComposeResult
from textual.containers import HorizontalGroup, Vertical, VerticalScroll
from textual.widgets import Label, Rule

from edceleste.containers.main_container import Container
from edceleste.ui.screens.dashboard.ed_dashboard_repository import EdDashboardRepository
from edceleste.ui.screens.dashboard.view_models.ship_card_view_model import (
    ALL_MODULES_HEALTHY_TEXT,
    ShipCardViewModel,
    ShipModuleRowViewModel,
)
from edceleste.ui.screens.dashboard.widgets.stats.widget_stat_bar import (
    FULL_PERCENT,
    ThickProgressBar,
)

MESSAGE_ID = "ship-summary-message"
BODY_ID = "ship-summary-body"
HEADER_ID = "ship-summary-header"
TOTALS_ID = "ship-summary-totals"
DAMAGED_ID = "ship-summary-damaged"
ENGINEERED_COUNT_ID = "ship-summary-engineered-count"
ENGINEERED_LIST_ID = "ship-summary-engineered-list"
HARDPOINTS_ID = "ship-summary-hardpoints"
CARGO_ID = "ship-summary-cargo"


class WidgetDamagedModule(Vertical):
    def __init__(self, module: ShipModuleRowViewModel, **kwargs) -> None:
        super().__init__(**kwargs)
        self.module = module

    def compose(self) -> ComposeResult:
        yield Label(self.module.name, markup=False)
        # Filled before mounting, the row can be replaced before its children
        # are there to be looked up.
        health_bar = ThickProgressBar(
            total=FULL_PERCENT, show_eta=False, show_percentage=False
        )
        health_bar.update(progress=self.module.health_fraction * FULL_PERCENT)
        with HorizontalGroup():
            yield health_bar
            yield Label(f" {self.module.health_text}")


class WidgetShipCardSummary(VerticalScroll):
    """The SHIP card in the rail. The expanded one is WidgetShipCard."""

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
        yield Label("", id=MESSAGE_ID, classes="ship-log-no-data")
        with Vertical(id=BODY_ID):
            yield Label("", id=HEADER_ID, markup=False)
            yield Label("", id=TOTALS_ID, markup=False)
            yield Rule()
            yield Label("NEEDS ATTENTION", classes="ship-summary-title")
            yield Vertical(id=DAMAGED_ID)
            yield Rule()
            yield Label("", id=ENGINEERED_COUNT_ID, classes="ship-summary-title")
            yield Label("", id=ENGINEERED_LIST_ID, markup=False)
            yield Rule()
            yield Label("HARDPOINTS", classes="ship-summary-title")
            yield Label("", id=HARDPOINTS_ID, markup=False)
            yield Rule()
            yield Label("", id=CARGO_ID, markup=False)

    def on_mount(self) -> None:
        self.stream_ship_card()

    @work
    async def stream_ship_card(self) -> None:
        """Textual worker that runs as long as the widget lives. Every new
        SHIP card from the repository is drawn at once by show_ship_card()."""
        async for card in self.ed_dashboard_repository.stream_ship_card():
            self.show_ship_card(card)

    def show_ship_card(self, card: ShipCardViewModel) -> None:
        """Without a loadout only the message is shown. Otherwise every section
        is replaced: header, totals, one health bar per damaged module (or a
        line that all are at 100%), the engineered modules, hardpoints and
        cargo."""
        message_label = self.query_one(f"#{MESSAGE_ID}", Label)
        message_label.update(card.loadout_message)
        message_label.display = bool(card.loadout_message)
        self.query_one(f"#{BODY_ID}").display = not card.loadout_message

        self.query_one(f"#{HEADER_ID}", Label).update(card.header)
        self.query_one(f"#{TOTALS_ID}", Label).update(
            f"POWER   {card.power_text}\n"
            f"MASS    {card.unladen_mass_text} unladen\n"
            f"REBUY   {card.rebuy_text}"
        )

        damaged = self.query_one(f"#{DAMAGED_ID}", Vertical)
        damaged.remove_children()
        if card.damaged_rows:
            damaged.mount_all(WidgetDamagedModule(row) for row in card.damaged_rows)
        else:
            damaged.mount(Label(ALL_MODULES_HEALTHY_TEXT))

        self.query_one(f"#{ENGINEERED_COUNT_ID}", Label).update(
            f"ENGINEERED   {card.engineered_count_text}"
        )
        engineered_list = self.query_one(f"#{ENGINEERED_LIST_ID}", Label)
        engineered_list.update(card.engineered_list_text)
        engineered_list.display = bool(card.engineered_list_text)

        self.query_one(f"#{HARDPOINTS_ID}", Label).update(card.hardpoints_text)
        self.query_one(f"#{CARGO_ID}", Label).update(f"CARGO   {card.cargo_text}")
