from textual.containers import VerticalScroll

from edceleste.services.models.keybinds_model import EdAction, Keybind
from edceleste.ui.widgets.common.widget_labeled_value_row import WidgetLabeledValueRow
from edceleste.ui.widgets.common.widget_section_header import WidgetSectionHeader


from edceleste.ui.screens.settings.widgets.widget_base_settings_container import (
    WidgetBaseSettingsContainer,
)


class WidgetKeybindsContainer(WidgetBaseSettingsContainer):
    DEFAULT_CLASSES = "settings-container"
    BORDER_TITLE = "KEYBINDS"

    def __init__(self, keybinds: list[Keybind], *args, **kwargs) -> None:
        """Read only section. keybinds are only shown, nothing here can change
        them, so this section never posts SectionSettingsChanged."""
        super().__init__(*args, **kwargs)
        self.keybinds = keybinds

    def compose(self):
        yield from super().compose()
        yield WidgetSectionHeader("LOADED KEYBINDS")
        with VerticalScroll(id="keybinds-entry-container"):
            for keybind in keybinds_of_pilot_commands(self.keybinds):
                yield WidgetLabeledValueRow(keybind.action, keybind_as_text(keybind))


def keybinds_of_pilot_commands(keybinds: list[Keybind]) -> list[Keybind]:
    """Drops the keys only routines use (RoutineAction), the pilot cannot
    say them as commands, so the list shows pilot commands only. A tag that
    is in both lists is kept, the parser stores it as an EdAction."""
    return [keybind for keybind in keybinds if isinstance(keybind.action, EdAction)]


def keybind_as_text(keybind: Keybind) -> str:
    """LeftShift+L, or "no keyboard key" for an action bound only elsewhere."""
    if keybind.key is None:
        return "no keyboard key"
    return "+".join([*keybind.modifiers, keybind.key])
