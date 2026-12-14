from typing import Protocol

from edceleste.protocols.base_service_protocol import BaseServiceProtocol
from edceleste.services.models.keybinds_model import (
    EdAction,
    GalaxyCameraAction,
    Keybind,
    RoutineAction,
)
from edceleste.services.models.settings_model import SettingsIssueModel, SettingsModel


class KeybindsProtocol(BaseServiceProtocol, Protocol):
    def load_keybinds(self) -> None:
        """Reads the newest .binds file from the keybindings path the service
        holds now (the saved settings, not the ones being edited) and fills
        the keybinds cache. Raises FileNotFoundError when there is no .binds
        file and MissingKeybindsError when an action we need is not in the
        file. On error the old cache stays as it was."""
        ...

    def get_keybinds(self) -> list[Keybind]:
        """Only reads the cache, never the disk. Empty until load_keybinds()
        or reload_service() worked. An action without a keyboard key is still
        in the list, with key=None."""
        ...

    def find_keybind_for_action_or_routine(
        self, action: EdAction | RoutineAction
    ) -> Keybind:
        """Looks the action up in the cache. Raises KeyError when the keybinds
        are not loaded yet. key=None means the action has no keyboard key."""
        ...

    def is_bound(self, action: EdAction | RoutineAction) -> bool:
        """True when the action can be pressed from the keyboard. Raises
        KeyError, like find_keybind_for_action_or_routine(), when the keybinds
        are not loaded yet."""
        ...

    async def press_keys_for_action_or_routine(
        self, action: EdAction | RoutineAction, hold_seconds: float = 0.0
    ) -> None:
        """Presses the action's keys in the game, one tap, or held down for
        hold_seconds when it is above 0. An action without a keyboard key only
        logs a warning and presses nothing, it returns None like a press, so
        check is_bound() first to know. Brings the game window to the
        front first and raises GameWindowNotFoundException when the game is
        not running. Raises KeyError when the keybinds are not loaded yet."""
        ...

    async def type_text_into_game(self, text: str) -> None:
        """Brings the game window to the front and types the text into the field
        that has the focus, no Enter is added. Raises
        GameWindowNotFoundException when the game is not running."""
        ...

    def find_menu_key_that_also_moves_the_galaxy_camera(
        self,
    ) -> tuple[RoutineAction, GalaxyCameraAction] | None:
        """A menu key of the galaxy map that shares its keyboard key with a
        camera move, with that camera move. None when there is no clash."""
        ...

    def validate_settings(
        self, new_settings: SettingsModel
    ) -> SettingsIssueModel | None:
        """Reads the .binds files from the keybindings path of settings that
        are not saved yet and checks that every action we need is there.
        Changes nothing in the service, the cache stays as it was. None means
        fine."""
        ...

    def reload_service(self) -> None:
        """Takes the keybindings path from the saved settings, empties the
        cache and loads it again with load_keybinds(). Raises like
        load_keybinds(), and then the cache stays empty."""
        ...
