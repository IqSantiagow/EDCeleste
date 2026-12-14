import unittest
from unittest.mock import AsyncMock, Mock, call, patch

from lxml import etree  # type: ignore

from edceleste.services.event_bus import EventBus
from edceleste.services.exceptions.game_window_exception import (
    GameWindowNotFoundException,
)
from edceleste.services import keybinds_service
from edceleste.services.game_window import GameWindow
from edceleste.services.keybinds_service import KeybindService
from edceleste.services.llm_service import SYSTEM_PROMPT
from edceleste.services.models.keybinds_model import (
    EdAction,
    GalaxyCameraAction,
    Keybind,
    MissingKeybindsError,
    RoutineAction,
)
from edceleste.services.models.settings_model import (
    LLMModel,
    PathModel,
    SettingsModel,
    SttModel,
    TTSModel,
)
from tests import TEST_BINDS_FILE_LOCATION
from edceleste.services.settings_service import SettingsService

KEYBINDS_PATH = "C:/keybinds"
# Some tags are in both lists (FocusLeftPanel), they are one keybind
REQUIRED_KEYBINDS_COUNT = len(set(EdAction) | set(RoutineAction))

SHIELD_CELL_ONLY_ON_JOYSTICK = (
    b"<UseShieldCell>"
    b'<Primary Device="SaitekX52" Key="Joy_5" />'
    b'<Secondary Device="{NoDevice}" Key="" />'
    b"</UseShieldCell>"
)

UI_SELECT_ONLY_ON_JOYSTICK = (
    b"<UI_Select>"
    b'<Primary Device="SaitekX52" Key="Joy_4" />'
    b'<Secondary Device="{NoDevice}" Key="" />'
    b"</UI_Select>"
)


def _binds_tree_with(action_xml: bytes):
    """The test binds file with one action element swapped for action_xml."""
    tree = etree.parse(str(TEST_BINDS_FILE_LOCATION))
    new_action = etree.fromstring(action_xml)
    old_action = tree.getroot().find(new_action.tag)
    tree.getroot().replace(old_action, new_action)
    return tree


def _make_settings(api_key: str) -> SettingsModel:
    return SettingsModel(
        paths=PathModel(journal_path="C:/j", keybindings_path="C:/k"),
        tts=TTSModel(volume=1.0),
        llm=LLMModel(api_key=api_key, system_prompt=SYSTEM_PROMPT),
        stt=SttModel(model="tiny.en"),
    )


class KeybindServiceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        glob_patcher = patch("edceleste.services.keybinds_service.glob.glob")
        getmtime_patcher = patch("edceleste.services.keybinds_service.os.path.getmtime")

        self.mock_glob = glob_patcher.start()
        self.mock_getmtime = getmtime_patcher.start()

        self.addCleanup(glob_patcher.stop)
        self.addCleanup(getmtime_patcher.stop)

        self.mock_glob.return_value = [str(TEST_BINDS_FILE_LOCATION)]
        self.mock_getmtime.return_value = 100

        self.settings_service = Mock(spec=SettingsService)

        self.settings_service.get_settings.return_value = _make_settings(
            api_key="sk-ant-test"
        )

        # The game is running and in front unless a test says otherwise
        self.game_window = Mock(spec=GameWindow)
        self.game_window.bring_to_front = AsyncMock(return_value=True)

        # Remembers the keys instead of pressing them for real
        self.keyboard = Mock()

    def _make_service(self):
        return KeybindService(
            keybinds_path=KEYBINDS_PATH,
            event_bus=EventBus(),
            settings_service=self.settings_service,
            game_window=self.game_window,
            key_presser=self.keyboard,
        )

    def _load_service_with(self, action_xml: bytes) -> KeybindService:
        tree = _binds_tree_with(action_xml)
        service = self._make_service()
        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value = tree
            service.load_keybinds()
        return service

    def test_finds_a_menu_key_that_moves_the_galaxy_camera(self):
        keys_of_camera_forward = {
            b'<Primary Device="Keyboard" Key="Key_W" />': (
                RoutineAction.UI_UP,
                GalaxyCameraAction.CAM_TRANSLATE_FORWARD,
            ),
            b'<Primary Device="Keyboard" Key="Key_W">'
            b'<Modifier Device="Keyboard" Key="Key_LeftShift" /></Primary>': None,
            b'<Primary Device="Keyboard" Key="Key_UpArrow" />': None,
        }
        for binding, clash in keys_of_camera_forward.items():
            with self.subTest(binding=binding):
                service = self._load_service_with(
                    b"<CamTranslateForward>" + binding + b"</CamTranslateForward>"
                )

                self.assertEqual(
                    service.find_menu_key_that_also_moves_the_galaxy_camera(), clash
                )

    def test_loads_without_the_camera_actions(self):
        tree = etree.parse(str(TEST_BINDS_FILE_LOCATION))
        for camera_action in GalaxyCameraAction:
            tree.getroot().remove(tree.getroot().find(camera_action.value))
        service = self._make_service()

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value = tree
            service.load_keybinds()

        self.assertIsNone(service.find_menu_key_that_also_moves_the_galaxy_camera())

    def test_should_raise_file_not_found_error_when_no_binds_files_found(self):
        self.mock_glob.return_value = []
        service = self._make_service()

        # KeybindService no longer loads keybinds in __init__ - that now
        # happens in load_keybinds()/reload_service(), driven by the
        # cold-start flow, so it is the explicit call that raises here.
        with self.assertRaises(FileNotFoundError):
            service.load_keybinds()

    def test_should_select_latest_binds_file_by_modification_time(self):
        self.mock_glob.return_value = [
            f"{KEYBINDS_PATH}/older.binds",
            f"{KEYBINDS_PATH}/newer.binds",
        ]
        self.mock_getmtime.side_effect = [100, 200]

        service = self._make_service()

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value.getroot.return_value = []

            # An empty root means every required keybind is absent, so the
            # explicit load_keybinds() call fails fast; we still assert the
            # newest file was the one parsed.
            with self.assertRaises(MissingKeybindsError):
                service.load_keybinds()

            mock_parse.assert_called_once_with(f"{KEYBINDS_PATH}/newer.binds")

    def test_should_load_only_required_keybinds_from_binds_file(self):
        service = self._make_service()

        service.load_keybinds()

        keybinds = service.get_keybinds()
        self.assertEqual(len(keybinds), REQUIRED_KEYBINDS_COUNT)

        keybinds_by_action = {kb.action: kb.key for kb in keybinds}
        self.assertEqual(keybinds_by_action["ToggleFlightAssist"], "Z")
        self.assertEqual(keybinds_by_action["UIFocus"], "LeftShift")
        self.assertEqual(keybinds_by_action["QuickCommsPanel"], "Enter")
        self.assertEqual(keybinds_by_action["ToggleCargoScoop"], "Home")
        self.assertEqual(keybinds_by_action["ExplorationFSSEnter"], "Apostrophe")
        self.assertNotIn("YawLeftButton", keybinds_by_action)

    def test_should_strip_key_prefix_from_all_loaded_keys(self):
        service = self._make_service()

        service.load_keybinds()

        for keybind in service.get_keybinds():
            self.assertFalse(keybind.key.startswith("Key_"))

    def test_should_replace_keybinds_when_load_keybinds_called_twice(self):
        service = self._make_service()

        service.load_keybinds()
        service.load_keybinds()

        self.assertEqual(len(service.get_keybinds()), REQUIRED_KEYBINDS_COUNT)

    def test_get_keybinds_returns_copy_not_internal_list(self):
        service = self._make_service()
        service.load_keybinds()

        returned = service.get_keybinds()
        returned.clear()

        self.assertEqual(len(service.get_keybinds()), REQUIRED_KEYBINDS_COUNT)

    def test_resolve_returns_keybind_for_action(self):
        service = self._make_service()
        service.load_keybinds()

        keybind = service.find_keybind_for_action_or_routine(
            EdAction.TOGGLE_FLIGHT_ASSIST
        )

        self.assertIsInstance(keybind, Keybind)
        self.assertEqual(keybind.action, EdAction.TOGGLE_FLIGHT_ASSIST)
        self.assertEqual(keybind.key, "Z")

    def test_every_action_resolves_after_load(self):
        # Exhaustiveness guard: adding an EdAction without a binding in the
        # fixture breaks this (via fail-fast on load), catching gaps at dev time.
        service = self._make_service()
        service.load_keybinds()

        for action in EdAction:
            self.assertIsInstance(
                service.find_keybind_for_action_or_routine(action), Keybind
            )

    def test_load_raises_missing_keybinds_error_when_action_absent(self):
        root = etree.fromstring(
            b"<Root><ToggleFlightAssist>"
            b'<Primary Device="Keyboard" Key="Key_Z" />'
            b"</ToggleFlightAssist></Root>"
        )

        service = self._make_service()

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value.getroot.return_value = root

            # KeybindService no longer loads keybinds in __init__ - that now
            # happens in the explicit load_keybinds() call, which is what
            # raises here.
            with self.assertRaises(MissingKeybindsError) as ctx:
                service.load_keybinds()

        self.assertIn(EdAction.SELECT_TARGET, ctx.exception.missing)
        self.assertNotIn(EdAction.TOGGLE_FLIGHT_ASSIST, ctx.exception.missing)

    def test_every_routine_action_resolves_after_load(self):
        service = self._make_service()
        service.load_keybinds()

        for routine_action in RoutineAction:
            self.assertIsInstance(
                service.find_keybind_for_action_or_routine(routine_action), Keybind
            )

    def test_should_not_report_tags_used_by_both_lists_as_missing(self):
        service = self._make_service()

        service.load_keybinds()

        self.assertTrue(service.is_bound(RoutineAction.FOCUS_LEFT_PANEL))
        self.assertTrue(service.is_bound(RoutineAction.GALAXY_MAP_OPEN))

    def test_load_raises_missing_keybinds_error_when_routine_tag_absent(self):
        tree = etree.parse(str(TEST_BINDS_FILE_LOCATION))
        ui_select = tree.getroot().find("UI_Select")
        tree.getroot().remove(ui_select)
        service = self._make_service()

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value = tree
            with self.assertRaises(MissingKeybindsError) as ctx:
                service.load_keybinds()

        self.assertEqual(ctx.exception.missing, {RoutineAction.UI_SELECT})

    # --- keyboard binding: modifiers, primary / secondary, unbound ---

    def test_should_read_modifier_of_keyboard_binding(self):
        service = self._make_service()
        service.load_keybinds()

        keybind = service.find_keybind_for_action_or_routine(
            EdAction.LANDING_GEAR_TOGGLE
        )

        self.assertEqual(keybind.key, "L")
        self.assertEqual(keybind.modifiers, ["LeftShift"])

    def test_should_read_every_modifier_when_binding_has_two(self):
        service = self._make_service()
        service.load_keybinds()

        keybind = service.find_keybind_for_action_or_routine(
            EdAction.NIGHT_VISION_TOGGLE
        )

        self.assertEqual(keybind.key, "L")
        self.assertEqual(keybind.modifiers, ["LeftControl", "LeftShift"])

    def test_should_have_no_modifiers_when_binding_has_none(self):
        service = self._make_service()
        service.load_keybinds()

        keybind = service.find_keybind_for_action_or_routine(
            EdAction.TOGGLE_FLIGHT_ASSIST
        )

        self.assertEqual(keybind.key, "Z")
        self.assertEqual(keybind.modifiers, [])

    def test_should_take_keyboard_secondary_when_primary_is_on_joystick(self):
        service = self._load_service_with(
            b"<LandingGearToggle>"
            b'<Primary Device="SaitekX52" Key="Joy_10" />'
            b'<Secondary Device="Keyboard" Key="Key_G">'
            b'<Modifier Device="Keyboard" Key="Key_LeftAlt" />'
            b"</Secondary>"
            b"</LandingGearToggle>"
        )

        keybind = service.find_keybind_for_action_or_routine(
            EdAction.LANDING_GEAR_TOGGLE
        )

        self.assertEqual(keybind.key, "G")
        self.assertEqual(keybind.modifiers, ["LeftAlt"])

    def test_should_mark_action_unbound_when_bound_only_to_joystick(self):
        # Loading must not fail: the action is in the file, just not on the keyboard
        service = self._load_service_with(SHIELD_CELL_ONLY_ON_JOYSTICK)

        self.assertIsNone(
            service.find_keybind_for_action_or_routine(EdAction.USE_SHIELD_CELL).key
        )
        self.assertFalse(service.is_bound(EdAction.USE_SHIELD_CELL))

    def test_should_mark_action_unbound_when_keyboard_key_needs_joystick_modifier(
        self,
    ):
        service = self._load_service_with(
            b"<UseShieldCell>"
            b'<Primary Device="Keyboard" Key="Key_C">'
            b'<Modifier Device="SaitekX52" Key="Joy_5" />'
            b"</Primary>"
            b'<Secondary Device="{NoDevice}" Key="" />'
            b"</UseShieldCell>"
        )

        self.assertFalse(service.is_bound(EdAction.USE_SHIELD_CELL))

    def test_should_mark_action_unbound_when_bound_to_nothing(self):
        service = self._load_service_with(
            b"<UseShieldCell>"
            b'<Primary Device="{NoDevice}" Key="" />'
            b'<Secondary Device="{NoDevice}" Key="" />'
            b"</UseShieldCell>"
        )

        self.assertFalse(service.is_bound(EdAction.USE_SHIELD_CELL))

    def test_is_bound_returns_true_for_keyboard_binding(self):
        service = self._make_service()
        service.load_keybinds()

        self.assertTrue(service.is_bound(EdAction.TOGGLE_FLIGHT_ASSIST))

    def test_normalize_key_strips_arrow_prefix_and_lowercases_direction(self):
        service = self._make_service()

        self.assertEqual(service._normalize_key("UpArrow"), "up")
        self.assertEqual(service._normalize_key("DownArrow"), "down")
        self.assertEqual(service._normalize_key("LeftArrow"), "left")
        self.assertEqual(service._normalize_key("RightArrow"), "right")

    def test_normalize_key_maps_left_shift_and_left_control_to_modifier_names(self):
        service = self._make_service()

        self.assertEqual(service._normalize_key("LeftShift"), "shiftleft")
        self.assertEqual(service._normalize_key("LeftControl"), "ctrlleft")

    def test_normalize_key_maps_punctuation_key_names_to_literal_characters(self):
        service = self._make_service()

        self.assertEqual(service._normalize_key("Apostrophe"), "'")
        self.assertEqual(service._normalize_key("BackSlash"), "\\")
        self.assertEqual(service._normalize_key("Comma"), ",")
        self.assertEqual(service._normalize_key("Period"), ".")
        self.assertEqual(service._normalize_key("Slash"), "/")

    def test_normalize_key_maps_right_and_alt_modifiers_to_modifier_names(self):
        service = self._make_service()

        self.assertEqual(service._normalize_key("RightShift"), "shiftright")
        self.assertEqual(service._normalize_key("RightControl"), "ctrlright")
        self.assertEqual(service._normalize_key("LeftAlt"), "altleft")
        self.assertEqual(service._normalize_key("RightAlt"), "altright")

    def test_normalize_key_lowercases_unmapped_keys_by_default(self):
        service = self._make_service()

        self.assertEqual(service._normalize_key("Z"), "z")
        self.assertEqual(service._normalize_key("Home"), "home")

    async def test_press_keys_for_action_presses_normalized_key_for_resolved_action(
        self,
    ):
        service = self._make_service()
        service.load_keybinds()

        await service.press_keys_for_action_or_routine(EdAction.TOGGLE_FLIGHT_ASSIST)

        self.keyboard.press.assert_called_once_with("z")

    async def test_press_keys_for_action_holds_modifier_while_pressing_key(self):
        service = self._make_service()
        service.load_keybinds()

        await service.press_keys_for_action_or_routine(EdAction.LANDING_GEAR_TOGGLE)

        self.assertEqual(
            self.keyboard.mock_calls,
            [call.keyDown("shiftleft"), call.press("l"), call.keyUp("shiftleft")],
        )

    async def test_press_keys_for_action_releases_two_modifiers_in_reverse_order(self):
        service = self._make_service()
        service.load_keybinds()

        await service.press_keys_for_action_or_routine(EdAction.NIGHT_VISION_TOGGLE)

        self.assertEqual(
            self.keyboard.mock_calls,
            [
                call.keyDown("ctrlleft"),
                call.keyDown("shiftleft"),
                call.press("l"),
                call.keyUp("shiftleft"),
                call.keyUp("ctrlleft"),
            ],
        )

    async def test_press_keys_for_action_releases_modifier_when_key_press_fails(self):
        service = self._make_service()
        service.load_keybinds()

        self.keyboard.press.side_effect = RuntimeError("press failed")
        with self.assertRaises(RuntimeError):
            await service.press_keys_for_action_or_routine(EdAction.LANDING_GEAR_TOGGLE)

        self.keyboard.keyUp.assert_called_once_with("shiftleft")

    async def test_press_keys_for_action_presses_nothing_when_action_is_unbound(self):
        service = self._load_service_with(SHIELD_CELL_ONLY_ON_JOYSTICK)

        await service.press_keys_for_action_or_routine(EdAction.USE_SHIELD_CELL)

        self.assertEqual(self.keyboard.mock_calls, [])
        self.game_window.bring_to_front.assert_not_awaited()

    # --- game window: keys go to the game, never to the terminal ---

    async def test_press_keys_for_action_brings_game_window_to_front_before_pressing(
        self,
    ):
        service = self._make_service()
        service.load_keybinds()
        steps = []
        self.game_window.bring_to_front.side_effect = lambda: (
            steps.append("bring game to front") or True
        )

        self.keyboard.press.side_effect = lambda key: steps.append(f"press {key}")
        await service.press_keys_for_action_or_routine(EdAction.TOGGLE_FLIGHT_ASSIST)

        self.assertEqual(steps, ["bring game to front", "press z"])

    async def test_press_keys_for_action_presses_nothing_when_game_window_not_found(
        self,
    ):
        service = self._make_service()
        service.load_keybinds()
        self.game_window.bring_to_front.return_value = False

        with self.assertRaises(GameWindowNotFoundException):
            await service.press_keys_for_action_or_routine(EdAction.LANDING_GEAR_TOGGLE)

        self.assertEqual(self.keyboard.mock_calls, [])

    async def test_event_bus_publish_of_ed_action_triggers_press_keys_for_action(self):
        event_bus = EventBus()
        service = KeybindService(
            keybinds_path=KEYBINDS_PATH,
            event_bus=event_bus,
            settings_service=self.settings_service,
            game_window=self.game_window,
            key_presser=self.keyboard,
        )
        service.load_keybinds()

        await event_bus.publish(EdAction.TOGGLE_FLIGHT_ASSIST)

        self.keyboard.press.assert_called_once_with("z")

    def test_should_press_keys_with_pydirectinput_when_no_key_presser_is_given(self):
        service = KeybindService(
            keybinds_path=KEYBINDS_PATH,
            event_bus=EventBus(),
            settings_service=self.settings_service,
            game_window=self.game_window,
        )

        self.assertIs(service.key_presser, keybinds_service.pydirectinput)

    def test_validate_settings_returns_issue_when_keybindings_path_empty(self):
        service = self._make_service()
        new_settings = _make_settings(api_key="sk-ant-test")
        new_settings.paths.keybindings_path = ""

        issue = service.validate_settings(new_settings)

        self.assertIsNotNone(issue)
        self.assertEqual(issue.field, "keybindings_path")

    def test_validate_settings_returns_issue_when_no_binds_files_found(self):
        service = self._make_service()
        self.mock_glob.return_value = []
        new_settings = _make_settings(api_key="sk-ant-test")

        issue = service.validate_settings(new_settings)

        self.assertIsNotNone(issue)
        self.assertEqual(issue.field, "keybindings_path")
        self.assertIn("No .binds files found", issue.message)

    def test_validate_settings_returns_no_issues_for_valid_binds_file(self):
        service = self._make_service()
        new_settings = _make_settings(api_key="sk-ant-test")

        issue = service.validate_settings(new_settings)

        self.assertIsNone(issue)

    def test_validate_settings_returns_no_issue_when_action_bound_only_to_joystick(
        self,
    ):
        service = self._make_service()
        tree = _binds_tree_with(SHIELD_CELL_ONLY_ON_JOYSTICK)

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value = tree
            issue = service.validate_settings(_make_settings(api_key="sk-ant-test"))

        self.assertIsNone(issue)

    def test_reload_service_reloads_keybinds_from_settings_service(self):
        service = self._make_service()
        new_settings = _make_settings(api_key="sk-ant-new")
        self.settings_service.get_settings.return_value = new_settings

        service.reload_service()

        self.assertEqual(service.keybinds_path, new_settings.paths.keybindings_path)
        self.assertEqual(len(service.get_keybinds()), REQUIRED_KEYBINDS_COUNT)

    # --- cold_start ---

    async def test_cold_start_yields_pending_status_first(self):
        service = self._make_service()
        service.reload_service = Mock()

        # ColdStartStatus is mutated in place and re-yielded on completion, so
        # the pending status must be inspected right after this first yield -
        # collecting every yield into a list first would show the mutated,
        # already-completed object instead.
        first_status = await service.cold_start().__anext__()

        self.assertEqual(first_status.service, "keybinds")
        self.assertFalse(first_status.is_critical)
        self.assertFalse(first_status.completed)
        self.assertIsNone(first_status.message)

    async def test_cold_start_yields_completed_status_when_reload_service_succeeds(
        self,
    ):
        service = self._make_service()
        service.reload_service = Mock()

        statuses = [status async for status in service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertIsNone(last_status.message)

    async def test_cold_start_yields_error_message_when_reload_service_fails(self):
        service = self._make_service()
        service.reload_service = Mock(side_effect=FileNotFoundError("no binds files"))

        statuses = [status async for status in service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertEqual(last_status.message, "no binds files")
        self.assertFalse(last_status.is_warning)

    async def test_cold_start_yields_no_warning_when_every_action_has_keyboard_key(
        self,
    ):
        service = self._make_service()

        statuses = [status async for status in service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertFalse(last_status.is_warning)
        self.assertIsNone(last_status.message)

    async def test_cold_start_yields_warning_when_action_has_no_keyboard_key(self):
        service = self._make_service()
        tree = _binds_tree_with(SHIELD_CELL_ONLY_ON_JOYSTICK)

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value = tree
            statuses = [status async for status in service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertTrue(last_status.is_warning)
        self.assertFalse(last_status.is_critical)
        self.assertEqual(last_status.message, "No keyboard key for: Use shield cell")

    async def test_cold_start_yields_warning_when_routine_key_has_no_keyboard_key(
        self,
    ):
        service = self._make_service()
        tree = _binds_tree_with(UI_SELECT_ONLY_ON_JOYSTICK)

        with patch("edceleste.services.keybinds_service.etree.parse") as mock_parse:
            mock_parse.return_value = tree
            statuses = [status async for status in service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.is_warning)
        self.assertEqual(last_status.message, "No keyboard key for: UI select")

    async def test_press_routine_key_presses_the_key_of_the_routine_action(self):
        service = self._make_service()
        service.load_keybinds()

        await service.press_routine_key(RoutineAction.UI_SELECT)

        self.keyboard.press.assert_called_once_with("space")

    # --- hold a routine key ---

    def _patch_sleep_to_write_into_keyboard_calls(self):
        """asyncio.sleep does not wait, it only writes "slept(seconds)" into the
        fake keyboard's calls, so a test sees the order: key down, wait, key up."""
        sleep_patcher = patch(
            "edceleste.services.keybinds_service.asyncio.sleep",
            new=AsyncMock(side_effect=lambda seconds: self.keyboard.slept(seconds)),
        )
        mock_sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)
        return mock_sleep

    async def test_hold_routine_key_holds_the_key_down_for_the_given_seconds(self):
        self._patch_sleep_to_write_into_keyboard_calls()
        service = self._make_service()
        service.load_keybinds()

        await service.hold_routine_key(RoutineAction.UI_SELECT, seconds=1.0)

        self.assertEqual(
            self.keyboard.mock_calls,
            [call.keyDown("space"), call.slept(1.0), call.keyUp("space")],
        )

    async def test_hold_routine_key_lets_the_key_go_when_the_wait_fails(self):
        mock_sleep = self._patch_sleep_to_write_into_keyboard_calls()
        mock_sleep.side_effect = RuntimeError("routine cancelled")
        service = self._make_service()
        service.load_keybinds()

        with self.assertRaises(RuntimeError):
            await service.hold_routine_key(RoutineAction.UI_SELECT, seconds=1.0)

        self.assertEqual(
            self.keyboard.mock_calls, [call.keyDown("space"), call.keyUp("space")]
        )

    async def test_hold_routine_key_holds_modifier_around_the_held_key(self):
        self._patch_sleep_to_write_into_keyboard_calls()
        service = self._load_service_with(
            b"<UI_Select>"
            b'<Primary Device="Keyboard" Key="Key_Space">'
            b'<Modifier Device="Keyboard" Key="Key_LeftShift" />'
            b"</Primary>"
            b"</UI_Select>"
        )

        await service.hold_routine_key(RoutineAction.UI_SELECT, seconds=0.5)

        self.assertEqual(
            self.keyboard.mock_calls,
            [
                call.keyDown("shiftleft"),
                call.keyDown("space"),
                call.slept(0.5),
                call.keyUp("space"),
                call.keyUp("shiftleft"),
            ],
        )

    async def test_hold_routine_key_holds_nothing_when_key_is_unbound(self):
        mock_sleep = self._patch_sleep_to_write_into_keyboard_calls()
        service = self._load_service_with(UI_SELECT_ONLY_ON_JOYSTICK)

        await service.hold_routine_key(RoutineAction.UI_SELECT, seconds=1.0)

        self.assertEqual(self.keyboard.mock_calls, [])
        mock_sleep.assert_not_awaited()

    async def test_hold_routine_key_holds_nothing_when_game_window_not_found(self):
        mock_sleep = self._patch_sleep_to_write_into_keyboard_calls()
        self.game_window.bring_to_front = AsyncMock(return_value=False)
        service = self._make_service()
        service.load_keybinds()

        with self.assertRaises(GameWindowNotFoundException):
            await service.hold_routine_key(RoutineAction.UI_SELECT, seconds=1.0)

        self.assertEqual(self.keyboard.mock_calls, [])
        mock_sleep.assert_not_awaited()

    # --- type text into the game ---

    async def test_type_text_into_game_types_the_text_with_shift_for_capitals(self):
        service = self._make_service()

        await service.type_text_into_game("Sol")

        self.keyboard.typewrite.assert_called_once_with(
            "Sol", interval=0.02, auto_shift=True
        )

    async def test_type_text_into_game_brings_game_window_to_front_first(self):
        order = Mock()
        order.attach_mock(self.game_window.bring_to_front, "bring_to_front")
        order.attach_mock(self.keyboard.typewrite, "typewrite")
        service = self._make_service()

        await service.type_text_into_game("Sol")

        self.assertEqual(
            [name for name, _, _ in order.mock_calls], ["bring_to_front", "typewrite"]
        )

    async def test_type_text_into_game_types_nothing_when_game_window_not_found(self):
        self.game_window.bring_to_front = AsyncMock(return_value=False)
        service = self._make_service()

        with self.assertRaises(GameWindowNotFoundException):
            await service.type_text_into_game("Sol")

        self.keyboard.typewrite.assert_not_called()


if __name__ == "__main__":
    unittest.main()
