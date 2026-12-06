import unittest

from edceleste.services.models.keybinds_model import EdAction, Keybind, RoutineAction
from edceleste.ui.screens.settings.widgets.keybinds.widget_keybinds_container import (
    keybind_as_text,
    keybinds_of_pilot_commands,
)


class TestKeybindsOfPilotCommands(unittest.TestCase):
    def test_should_drop_keys_that_only_routines_use(self):
        pilot_keybind = Keybind(action=EdAction.TOGGLE_FLIGHT_ASSIST, key="Z")
        routine_keybind = Keybind(action=RoutineAction.UI_SELECT, key="Space")

        self.assertEqual(
            keybinds_of_pilot_commands([routine_keybind, pilot_keybind]),
            [pilot_keybind],
        )


class TestKeybindAsText(unittest.TestCase):
    def test_should_show_only_the_key_when_there_is_no_modifier(self):
        keybind = Keybind(action=EdAction.TOGGLE_FLIGHT_ASSIST, key="Z")

        self.assertEqual(keybind_as_text(keybind), "Z")

    def test_should_join_modifiers_and_key_with_plus(self):
        keybind = Keybind(
            action=EdAction.NIGHT_VISION_TOGGLE,
            key="L",
            modifiers=["LeftControl", "LeftShift"],
        )

        self.assertEqual(keybind_as_text(keybind), "LeftControl+LeftShift+L")

    def test_should_say_no_keyboard_key_when_action_is_unbound(self):
        keybind = Keybind(action=EdAction.USE_SHIELD_CELL, key=None)

        self.assertEqual(keybind_as_text(keybind), "no keyboard key")


if __name__ == "__main__":
    unittest.main()
