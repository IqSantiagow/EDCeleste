from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import Label, TabPane

SHIP_LOG_TAB_LOG = "ship-log-tab-log"
SHIP_LOG_TAB_SHIP = "ship-log-tab-ship"
SHIP_LOG_TAB_STATION = "ship-log-tab-stn"
SHIP_LOG_TAB_SYSTEM = "ship-log-tab-sys"

# Marks the TabbedContent that holds the cards. A card may have sub-tabs of its
# own, and those must not be treated as cards.
SHIP_LOG_TABS_CLASS = "ship-log-tabs"

SHIP_LOG_TAB_LOG_KEY = "f1"

# The other cockpit cards: (title, tab id, key that opens it), in the order of
# the tabs. Each one gets its own content in due course; for now they show a
# placeholder.
SHIP_LOG_PLACEHOLDER_TABS = (
    ("SHIP", SHIP_LOG_TAB_SHIP, "f2"),
    ("ENG", "ship-log-tab-eng", "f3"),
    ("STN", SHIP_LOG_TAB_STATION, "f4"),
    ("SYS", SHIP_LOG_TAB_SYSTEM, "f5"),
    ("NAV", "ship-log-tab-nav", "f6"),
    ("LDG", "ship-log-tab-ldg", "f7"),
)

# (key, tab id) of every card including LOG, in the order of the tabs.
SHIP_LOG_CARD_KEYS = (
    (SHIP_LOG_TAB_LOG_KEY, SHIP_LOG_TAB_LOG),
    *((key, tab_id) for _, tab_id, key in SHIP_LOG_PLACEHOLDER_TABS),
)

ALWAYS_EXPANDED_TABS = (SHIP_LOG_TAB_STATION, SHIP_LOG_TAB_SYSTEM)


def compose_placeholder_tab_panes(
    real_cards: dict[str, Widget] | None = None,
) -> ComposeResult:
    """Yields one TabPane for every card in SHIP_LOG_PLACEHOLDER_TABS, in that
    order. real_cards maps a tab id to the widget that card already has, e.g.
    the station market. A tab without a real card gets a "NO DATA" label.
    None or an empty dict means every tab is a placeholder."""
    real_cards = real_cards or {}
    for tab_title, tab_id, _ in SHIP_LOG_PLACEHOLDER_TABS:
        content = real_cards.get(tab_id) or Label("NO DATA", classes="ship-log-no-data")
        yield TabPane(tab_title, content, id=tab_id)
