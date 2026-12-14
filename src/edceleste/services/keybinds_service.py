import asyncio
from collections.abc import AsyncGenerator
import glob
import logging
import os

from edceleste.services.event_bus import EventBus
from edceleste.services.exceptions.game_window_exception import (
    GameWindowNotFoundException,
)
from edceleste.services.game_window import GameWindow
from edceleste.services.models.cold_start_status import ColdStartStatus
from edceleste.services.settings_service import SettingsService
from edceleste.services.models.keybinds_model import (
    EdAction,
    GalaxyCameraAction,
    Keybind,
    MissingKeybindsError,
    RoutineAction,
    action_in_plain_words,
)
from lxml import etree  # type: ignore

from edceleste.services.models.settings_model import (
    SettingsIssueModel,
    SettingsModel,
)  # type: ignore

logger = logging.getLogger(__name__)

# The pause between typed characters, the same as COVAS:NEXT uses for system names
TYPING_PAUSE_SECONDS = 0.02

try:
    import pydirectinput
except ImportError:  # pydirectinput needs ctypes.WinDLL, so it only imports on Windows

    class _PydirectinputStub:
        @staticmethod
        def press(key: str) -> None:
            """Lets the module import outside Windows. Pressing a key still fails."""
            raise RuntimeError("pydirectinput is only available on Windows")

        @staticmethod
        def keyDown(key: str) -> None:
            """Lets the module import outside Windows. Holding a key still fails."""
            raise RuntimeError("pydirectinput is only available on Windows")

        @staticmethod
        def keyUp(key: str) -> None:
            """Lets the module import outside Windows. Letting go still fails."""
            raise RuntimeError("pydirectinput is only available on Windows")

        @staticmethod
        def typewrite(
            text: str, interval: float = 0.0, auto_shift: bool = False
        ) -> None:
            """Lets the module import outside Windows. Typing still fails."""
            raise RuntimeError("pydirectinput is only available on Windows")

    pydirectinput = _PydirectinputStub()  # type: ignore[assignment]


class KeybindService:
    def __init__(
        self,
        keybinds_path: str,
        event_bus: EventBus,
        settings_service: SettingsService,
        game_window: GameWindow,
        key_presser=None,
    ) -> None:
        """Only stores the dependencies and subscribes to the event bus. The
        .binds file is not read here, that happens in reload_service().

        key_presser is pydirectinput by default, tests pass a fake, so no real
        key is pressed.

        Subscriptions:
        - EdAction -> press_keys_for_action_or_routine
        - RoutineAction -> press_keys_for_action_or_routine
        """
        self.__settings_service = settings_service
        self.keybinds_path = keybinds_path
        self.game_window = game_window
        # used for tests
        self.key_presser = key_presser or pydirectinput
        self._keybinds_by_action: dict[EdAction | RoutineAction, Keybind] = {}
        self._galaxy_camera_keybinds: list[Keybind] = []
        self._event_bus = event_bus
        self._event_bus.subscribe(EdAction, self.press_keys_for_action_or_routine)
        self._event_bus.subscribe(RoutineAction, self.press_keys_for_action_or_routine)

    def load_keybinds(self):
        """Reads the game's keybinds from disk.

        1. Finds every .binds file in keybinds_path, raises FileNotFoundError
           when there is none.
        2. Takes the newest file, the one the game wrote last.
        3. Parses it and raises MissingKeybindsError when an action we use is
           not in the file.
        4. Only then replaces the loaded keybinds, so a failed load keeps the
           old ones.
        5. Reads the galaxy map camera keys from the same file, they are not
           required.
        """
        found_binds_files = self._get_bind_files_or_throw_if_none(self.keybinds_path)

        latest_file = max(found_binds_files, key=os.path.getmtime)

        loaded = self._parse_keybinds(latest_file)

        self._validate_missing_keybinds(loaded)

        self._keybinds_by_action = loaded
        self._galaxy_camera_keybinds = self._read_galaxy_camera_keybinds(latest_file)

        logger.info(
            f"Loaded {len(self._keybinds_by_action)} keybinds from {self.keybinds_path}"
        )

    def get_keybinds(self) -> list[Keybind]:
        """A copy of the loaded keybinds, unbound actions included (key None).
        Empty before load_keybinds() ran."""
        return list(self._keybinds_by_action.values())

    def find_keybind_for_action_or_routine(
        self, action: EdAction | RoutineAction
    ) -> Keybind:
        """Looks the action up in the loaded keybinds, nothing is read from
        disk. Raises KeyError when the keybinds are not loaded yet."""
        return self._keybinds_by_action[action]

    def is_bound(self, action: EdAction | RoutineAction) -> bool:
        """False when the action has no keyboard key, e.g. it is bound only
        to a joystick. Raises KeyError when the keybinds are not loaded yet."""
        return self.find_keybind_for_action_or_routine(action).key is not None

    def find_menu_key_that_also_moves_the_galaxy_camera(
        self,
    ) -> tuple[RoutineAction, GalaxyCameraAction] | None:
        """The first menu key of the galaxy map (UI up, UI right) that is bound
        to the same key with the same modifiers as a camera move, with that camera
        action. None when there is no such clash, also when the camera actions
        have no keyboard key or the keybinds are not loaded."""
        for menu_action in (RoutineAction.UI_UP, RoutineAction.UI_RIGHT):
            menu_keybind = self._keybinds_by_action.get(menu_action)
            if menu_keybind is None or menu_keybind.key is None:
                continue
            for camera_keybind in self._galaxy_camera_keybinds:
                if camera_keybind.key == menu_keybind.key and set(
                    camera_keybind.modifiers
                ) == set(menu_keybind.modifiers):
                    return menu_action, GalaxyCameraAction(camera_keybind.action)
        return None

    async def press_keys_for_action_or_routine(
        self, action: EdAction | RoutineAction, hold_seconds: float = 0.0
    ) -> None:
        """Presses the action's keys in the game. Runs when an EdAction or a
        RoutineAction is published on the event bus, when the PerformGameAction
        tool calls it and from press_routine_key and hold_routine_key.
        Returns None in every case, also when the action has no keyboard key,
        so the caller has to check is_bound() to know whether a key was
        pressed. Raises KeyError when the keybinds are not loaded yet.

        1. No keyboard key -> logs a warning and presses nothing.
        2. Brings the game window to the front, otherwise the key would be
           typed into our terminal. Raises GameWindowNotFoundException when
           the game is not running.
        3. Holds the modifiers down, presses the key, then lets the modifiers
           go in reverse order. The modifiers are let go even when the press
           fails, the error is raised after that.
        4. With hold_seconds above 0 the key is held down for that long
           instead of tapped, and it is let go even when the wait fails or is
           cancelled.
        """
        keybind = self.find_keybind_for_action_or_routine(action)
        if keybind.key is None:
            logger.warning(
                f"Action '{action.value}' has no keyboard key, nothing is pressed"
            )
            return

        await self._bring_game_window_to_front_or_raise(
            f"'{action.value}' is not pressed"
        )

        normalized_key = self._normalize_key(keybind.key)
        normalized_modifiers = [self._normalize_key(m) for m in keybind.modifiers]

        for modifier in normalized_modifiers:
            self.key_presser.keyDown(modifier)
        try:
            await self._tap_or_hold_key(normalized_key, hold_seconds)
        finally:
            # Always let go of the modifiers, a stuck Shift breaks the game controls
            for modifier in reversed(normalized_modifiers):
                self.key_presser.keyUp(modifier)

        logger.info(
            f"Performing action '{action.value}' bound to key "
            f"'{'+'.join([*normalized_modifiers, normalized_key])}'"
        )

    async def press_routine_key(self, action: RoutineAction) -> None:
        """The entry point a routine uses to tap one menu key. It only calls
        press_keys_for_action_or_routine(action) with no hold, the name and the
        RoutineAction type say that the caller is a routine. Same errors: no
        game window raises GameWindowNotFoundException, keybinds not loaded
        raise KeyError, no keyboard key logs a warning and presses nothing."""
        await self.press_keys_for_action_or_routine(action)

    async def hold_routine_key(self, action: RoutineAction, seconds: float) -> None:
        """The entry point a routine uses to hold one menu key down, e.g. select
        for one second. It only calls
        press_keys_for_action_or_routine(action, hold_seconds=seconds), so the
        modifiers, the game window check and the errors are the same: no game
        window raises GameWindowNotFoundException, keybinds not loaded raise
        KeyError, no keyboard key logs a warning and holds nothing. The key is
        let go even when the routine is cancelled during the wait, the
        cancellation (CancelledError) is raised after that."""
        await self.press_keys_for_action_or_routine(action, hold_seconds=seconds)

    async def type_text_into_game(self, text: str) -> None:
        """Types the text into the game window, e.g. a system name in a search
        field. The field has to have the focus already, this only types.

        1. Brings the game window to the front, otherwise the text would be
           typed into our terminal. Raises GameWindowNotFoundException when
           the game is not running, nothing is typed then.
        2. Types it character by character with a pause of
           TYPING_PAUSE_SECONDS, in a thread so the UI does not freeze.
           Capital letters and signs that need Shift are typed with Shift.
           Errors from pydirectinput are not caught. What it does with a
           character that has no key on a US keyboard is not handled here.
           Cancelling the routine does not stop the typing already started
           in the thread, it ends after the last character.
        No Enter is added at the end, a newline in the text is typed as Enter.
        Returns None.
        """
        await self._bring_game_window_to_front_or_raise("the text is not typed")
        await asyncio.to_thread(
            self.key_presser.typewrite,
            text,
            interval=TYPING_PAUSE_SECONDS,
            auto_shift=True,
        )

    async def _bring_game_window_to_front_or_raise(self, what_is_not_done: str) -> None:
        """A key pressed or text typed while the terminal has focus would land in
        the terminal, so this switches the focus of the system to the game
        window (nothing happens when it is already in front). Returns None.
        Raises GameWindowNotFoundException, with what_is_not_done in its
        message, when the game window cannot be brought to the front."""
        if not await self.game_window.bring_to_front():
            raise GameWindowNotFoundException(
                f"Game window not found, {what_is_not_done}"
            )

    async def _tap_or_hold_key(self, key: str, hold_seconds: float) -> None:
        """The modifiers are not handled here, the caller does it. A
        hold_seconds of 0 or less is one tap. Otherwise the key goes down,
        waits with asyncio.sleep and goes up in a finally, so a failed or
        cancelled wait never leaves the key stuck down. Errors of the key
        presser and the cancellation are raised after the key is up."""
        if hold_seconds <= 0:
            self.key_presser.press(key)
            return
        self.key_presser.keyDown(key)
        try:
            await asyncio.sleep(hold_seconds)
        finally:
            self.key_presser.keyUp(key)

    def _normalize_key(self, key: str) -> str:
        """Translates a key name from the .binds file (without "Key_") into the
        name pydirectinput understands, e.g. "UpArrow" -> "up",
        "LeftShift" -> "shiftleft", "Comma" -> ",". Any other key is just
        lowercased. The first matching rule wins, so the order matters:
        "BackSlash" must be checked before "Slash"."""
        if "Arrow" in key:
            return key.replace("Arrow", "").lower()
        if "LeftShift" in key:
            return "shiftleft"
        if "RightShift" in key:
            return "shiftright"
        if "LeftControl" in key:
            return "ctrlleft"
        if "RightControl" in key:
            return "ctrlright"
        if "LeftAlt" in key:
            return "altleft"
        if "RightAlt" in key:
            return "altright"
        if "Apostrophe" in key:
            return "'"
        if "BackSlash" in key:
            return "\\"
        if "Comma" in key:
            return ","
        if "Period" in key:
            return "."
        if "Slash" in key:
            return "/"

        return key.lower()

    def validate_settings(
        self, new_settings: SettingsModel
    ) -> SettingsIssueModel | None:
        """Checks the keybindings path of new settings before they are saved.
        Reads the disk.

        Checks in order and returns the first issue:
        1. the path is set,
        2. the folder has at least one .binds file,
        3. that file has every action we use.
        Returns None when everything is fine. Other errors, e.g. a broken XML
        file, are not caught and are raised.
        """
        if not new_settings.paths.keybindings_path:
            return SettingsIssueModel(
                section="paths",
                field="keybindings_path",
                message="Keybindings path is not set.",
            )

        try:
            self._get_bind_files_or_throw_if_none(new_settings.paths.keybindings_path)
        except FileNotFoundError as e:
            return SettingsIssueModel(
                section="paths",
                field="keybindings_path",
                message=str(e),
            )

        try:
            self._validate_missing_keybinds(
                self._parse_keybinds(
                    self._get_bind_files_or_throw_if_none(
                        new_settings.paths.keybindings_path
                    )[0]
                )
            )
        except MissingKeybindsError as e:
            return SettingsIssueModel(
                section="paths",
                field="keybindings_path",
                message=str(e),
            )
        return None

    def _get_bind_files_or_throw_if_none(self, path: str) -> list[str]:
        """Only looks directly in path, not in subfolders. The files come in
        no particular order."""
        found_binds_files = glob.glob(path + "/*.binds")

        if not found_binds_files:
            logger.warning(f"No .binds files found in {path}")
            raise FileNotFoundError(f"No .binds files found in {path}")

        return found_binds_files

    def _parse_keybinds(self, file) -> dict[EdAction | RoutineAction, Keybind]:
        """Reads the .binds XML file. Keeps only the actions listed in
        EdAction or RoutineAction, every other tag and XML comment is skipped.
        A tag in both enums is stored as an EdAction, EdAction is tried first.
        An action without a keyboard binding is still kept, with key None. An
        action whose tag is not in the file is not in the result, that is
        what _validate_missing_keybinds reports. A broken XML file raises
        lxml's XMLSyntaxError and a missing file raises OSError, neither is
        caught here."""
        tree = etree.parse(file)
        root = tree.getroot()
        loaded: dict[EdAction | RoutineAction, Keybind] = {}
        for child in root:
            action: EdAction | RoutineAction
            try:
                action = EdAction(child.tag)
            except (ValueError, TypeError):
                try:
                    action = RoutineAction(child.tag)
                except (ValueError, TypeError):
                    continue  # tag we don't map (or an XML comment) -> skip
            loaded[action] = self._read_keyboard_keybind(action, child)
        return loaded

    def _read_galaxy_camera_keybinds(self, file) -> list[Keybind]:
        """The keyboard keys of the GalaxyCameraAction moves in the .binds file. An
        action that is not in the file is left out, one without a keyboard key is in
        the list with key None. A broken or missing file raises as in
        _parse_keybinds()."""
        root = etree.parse(file).getroot()
        return [
            self._read_keyboard_keybind(action, element)
            for action in GalaxyCameraAction
            if (element := root.find(action.value)) is not None
        ]

    def _read_keyboard_keybind(
        self,
        action: EdAction | RoutineAction | GalaxyCameraAction,
        action_element,
    ) -> Keybind:
        """The primary binding if it is on the keyboard, otherwise the
        secondary one. A binding with a joystick modifier is skipped too. With
        no keyboard binding at all the action is unbound (key None). The
        "Key_" prefix is cut from every key name."""
        primary = action_element.find("Primary")
        secondary = action_element.find("Secondary")
        for binding in (primary, secondary):
            if binding is None or binding.get("Device") != "Keyboard":
                continue
            modifiers = binding.findall("Modifier")
            # A modifier on a joystick can't be pressed from the keyboard
            if any(modifier.get("Device") != "Keyboard" for modifier in modifiers):
                continue
            return Keybind(
                action=action,
                key=binding.get("Key").removeprefix("Key_"),
                modifiers=[
                    modifier.get("Key").removeprefix("Key_") for modifier in modifiers
                ],
            )
        return Keybind(action=action, key=None)

    def _validate_missing_keybinds(
        self, loaded: dict[EdAction | RoutineAction, Keybind]
    ) -> None:
        """Raises MissingKeybindsError with every EdAction and RoutineAction
        that is not in the file at all. An action that is in the file but has
        no keyboard key is not missing. A tag that is in both enums is one tag:
        the enums compare equal by their text, so the parser's key (always an
        EdAction) covers both."""
        missing = (set(EdAction) | set(RoutineAction)) - loaded.keys()
        if missing:
            raise MissingKeybindsError(missing)

    def reload_service(self):
        """Reads the keybinds again from the path in the saved settings.
        Called by cold_start() and after the settings change.
        The old keybinds are dropped first, so when loading fails no action is
        known any more. Errors from load_keybinds() are raised."""
        new_settings = self.__settings_service.get_settings()
        self.keybinds_path = new_settings.paths.keybindings_path
        self._keybinds_by_action.clear()
        self._galaxy_camera_keybinds.clear()

        self.load_keybinds()

    async def cold_start(self) -> AsyncGenerator[ColdStartStatus, None]:
        """Startup check shown in the system check screen.

        1. Yields a "not completed" status, so the UI shows a spinner.
        2. Loads the keybinds (reload_service).
        3. Yields completed. Actions without a keyboard key make it a warning
           that lists them in plain words. Never raises, a failed load ends up
           in the status message.
        """
        status = ColdStartStatus(
            service="keybinds",
            message=None,
            is_critical=False,
            completed=False,
        )
        yield status

        try:
            self.reload_service()
            unbound_actions = [
                keybind.action
                for keybind in self._keybinds_by_action.values()
                if keybind.key is None
            ]
            if unbound_actions:
                unbound_names = [action_in_plain_words(a) for a in unbound_actions]
                logger.warning(f"Actions without a keyboard key: {unbound_names}")
                status.is_warning = True
                status.message = f"No keyboard key for: {', '.join(unbound_names)}"
            status.completed = True
            yield status
        except Exception as e:
            status.completed = True
            status.message = str(e)
            yield status
