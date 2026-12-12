import asyncio
import sys
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np

from edceleste.services.exceptions.stt_exception import SttException
from edceleste.services.llm_service import SYSTEM_PROMPT
from edceleste.services.models.service_status import ServiceState, ServiceStatus
from edceleste.services.models.settings_model import (
    LLMModel,
    PathModel,
    SettingsModel,
    SttModel,
    TTSModel,
)
from edceleste.services.settings_service import SettingsService
from edceleste.services.stt_service import GAME_VOCABULARY_PROMPT, SttService

MODEL = "tiny.en"


def _make_settings(
    model: str,
    enabled: bool = True,
    input_device: int | None = None,
    hotkey: str | None = None,
) -> SettingsModel:
    return SettingsModel(
        paths=PathModel(journal_path="C:/j", keybindings_path="C:/k"),
        tts=TTSModel(volume=1.0),
        llm=LLMModel(api_key="sk-ant-test", system_prompt=SYSTEM_PROMPT),
        stt=SttModel(
            model=model, enabled=enabled, input_device=input_device, hotkey=hotkey
        ),
    )


class SttServiceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # sounddevice needs a working PortAudio install; fake the module so
        # tests run on systems (like headless CI) that don't have it.
        self.fake_sounddevice_module = MagicMock()
        sounddevice_patcher = patch.dict(
            sys.modules, {"sounddevice": self.fake_sounddevice_module}
        )
        sounddevice_patcher.start()
        self.addCleanup(sounddevice_patcher.stop)

        load_model_patcher = patch("edceleste.services.stt_service.whisper.load_model")

        self.mock_load_model = load_model_patcher.start()

        self.addCleanup(load_model_patcher.stop)

        self.mock_whisper_model = self.mock_load_model.return_value
        self.mock_whisper_model.transcribe.return_value = {
            "text": "Turn on the engines"
        }

        self.mock_input_stream_cls = self.fake_sounddevice_module.InputStream
        self.mock_stream = MagicMock()
        self.mock_input_stream_cls.return_value = self.mock_stream

        self.settings_service = Mock(spec=SettingsService)
        self.settings_service.get_settings.return_value = _make_settings(model=MODEL)

        self.hotkey_protocol = Mock()
        self.speaker_protocol = Mock()
        self.routine_runner_protocol = Mock()
        self.service = SttService(
            settings_service=self.settings_service,
            hotkey_protocol=self.hotkey_protocol,
            speaker_protocol=self.speaker_protocol,
            routine_runner_protocol=self.routine_runner_protocol,
        )
        # SttService no longer loads its settings in __init__ - that now
        # happens in reload_service(), driven by the cold-start flow. Call it
        # here so self.model/self.enabled reflect the settings above before
        # each test runs.
        self.service.reload_service()

    # --- status for the app header ---

    async def _latest_status(self) -> ServiceStatus:
        """The status a new listener of stream_status() gets at once."""
        stream = self.service.stream_status()
        try:
            return await asyncio.wait_for(stream.__anext__(), timeout=1)
        finally:
            await stream.aclose()

    async def test_status_is_ok_after_reload_when_stt_is_on(self):
        status = await self._latest_status()

        self.assertEqual(status, ServiceStatus(ServiceState.OK, "Speech-to-text is on"))

    async def test_status_is_off_after_reload_when_stt_is_switched_off(self):
        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, enabled=False
        )

        self.service.reload_service()

        status = await self._latest_status()
        self.assertEqual(
            status,
            ServiceStatus(
                ServiceState.OFF, "Speech-to-text is switched off in settings"
            ),
        )

    async def test_status_is_ok_when_the_microphone_opens(self):
        self.service.start_recording()

        status = await self._latest_status()

        self.assertEqual(status, ServiceStatus(ServiceState.OK, "The microphone works"))

    async def test_status_is_error_and_stream_is_dropped_when_the_microphone_fails(
        self,
    ):
        # The stream object exists and is already stored when start() fails
        self.mock_stream.start.side_effect = OSError("no device")

        with self.assertRaises(OSError):
            self.service.start_recording()

        status = await self._latest_status()
        self.assertEqual(
            status,
            ServiceStatus(
                ServiceState.ERROR, "The microphone cannot be opened: no device"
            ),
        )
        self.assertIsNone(self.service._recording_stream)

    async def test_status_is_error_when_whisper_fails_to_transcribe(self):
        self.mock_whisper_model.transcribe.side_effect = RuntimeError("CUDA error")
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        with self.assertRaises(RuntimeError):
            self.service.stop_recording_and_transcribe()

        self.assertEqual(
            await self._latest_status(),
            ServiceStatus(ServiceState.ERROR, "Speech-to-text failed: CUDA error"),
        )

    async def test_status_is_error_when_whisper_fails_to_load_at_transcription(self):
        self.mock_load_model.side_effect = RuntimeError("No network")
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        with self.assertRaises(RuntimeError):
            self.service.stop_recording_and_transcribe()

        self.assertEqual(
            await self._latest_status(),
            ServiceStatus(ServiceState.ERROR, "Speech-to-text failed: No network"),
        )

    # --- start_recording ---

    def test_start_recording_raises_when_disabled(self):
        self.service.enabled = False

        with self.assertRaises(SttException):
            self.service.start_recording()

        self.mock_input_stream_cls.assert_not_called()

    def test_start_recording_raises_when_already_recording(self):
        self.service.start_recording()

        with self.assertRaises(SttException):
            self.service.start_recording()

    def test_start_recording_opens_and_starts_stream(self):
        self.service.start_recording()

        self.mock_input_stream_cls.assert_called_once()
        self.mock_stream.start.assert_called_once()

    def test_start_recording_resets_recorded_frames(self):
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        self.service.start_recording()

        self.assertEqual(self.service._recorded_frames, [])

    def test_start_recording_stops_the_running_routine(self):
        self.service.start_recording()

        self.routine_runner_protocol.stop_current_routine.assert_called_once_with()

    def test_start_recording_makes_celeste_go_silent(self):
        self.service.start_recording()

        self.speaker_protocol.stop_speaking.assert_called_once_with()

    def test_start_recording_makes_celeste_go_silent_before_the_microphone_opens(
        self,
    ):
        microphone_was_opened = []
        self.speaker_protocol.stop_speaking.side_effect = lambda: (
            microphone_was_opened.append(self.mock_input_stream_cls.called)
        )

        self.service.start_recording()

        self.assertEqual(microphone_was_opened, [False])

    def test_start_recording_leaves_celeste_alone_when_disabled(self):
        self.service.enabled = False

        with self.assertRaises(SttException):
            self.service.start_recording()

        self.speaker_protocol.stop_speaking.assert_not_called()

    def test_start_recording_does_not_silence_celeste_again_when_already_recording(
        self,
    ):
        self.service.start_recording()

        with self.assertRaises(SttException):
            self.service.start_recording()

        self.speaker_protocol.stop_speaking.assert_called_once_with()

    # --- stop_recording_and_transcribe ---

    def test_stop_recording_and_transcribe_raises_when_no_recording_in_progress(self):
        with self.assertRaises(SttException):
            self.service.stop_recording_and_transcribe()

    def test_stop_recording_and_transcribe_stops_and_closes_stream(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        self.service.stop_recording_and_transcribe()

        self.mock_stream.stop.assert_called_once()
        self.mock_stream.close.assert_called_once()

    def test_stop_recording_and_transcribe_clears_stream_reference(self):
        self.service.start_recording()

        self.service.stop_recording_and_transcribe()

        self.assertIsNone(self.service._recording_stream)

    async def test_stop_recording_and_transcribe_queues_nothing_when_no_frames_captured(
        self,
    ):
        self.service._app_loop = asyncio.get_running_loop()
        self.service.start_recording()
        # _recorded_frames already empty after start_recording

        self.service.stop_recording_and_transcribe()
        await asyncio.sleep(0)

        self.assertTrue(self.service._stt_queue.empty())
        self.mock_whisper_model.transcribe.assert_not_called()

    def test_stop_recording_and_transcribe_raises_when_model_not_set(self):
        self.service.model = None
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        with self.assertRaises(SttException):
            self.service.stop_recording_and_transcribe()

        self.mock_whisper_model.transcribe.assert_not_called()

    async def test_stop_recording_and_transcribe_puts_transcribed_text_in_queue(self):
        next_text = asyncio.create_task(anext(self.service.consume_stt_queue()))
        await asyncio.sleep(0)  # the consumer waits, the loop is known now
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        result = self.service.stop_recording_and_transcribe()

        self.assertIsNone(result)
        self.assertEqual(await next_text, "Turn on the engines")
        self.mock_whisper_model.transcribe.assert_called_once()

    def test_stop_recording_and_transcribe_prompts_whisper_with_game_vocabulary(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        self.service.stop_recording_and_transcribe()

        transcribe_arguments = self.mock_whisper_model.transcribe.call_args.kwargs
        self.assertEqual(transcribe_arguments["initial_prompt"], GAME_VOCABULARY_PROMPT)

    async def test_stop_recording_and_transcribe_queues_nothing_when_text_empty(
        self,
    ):
        self.service._app_loop = asyncio.get_running_loop()
        self.mock_whisper_model.transcribe.return_value = {"text": ""}
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        self.service.stop_recording_and_transcribe()
        await asyncio.sleep(0)

        self.assertTrue(self.service._stt_queue.empty())

    def test_stop_recording_and_transcribe_loads_whisper_model_lazily_on_first_call(
        self,
    ):
        self.mock_load_model.assert_not_called()  # not loaded during __init__

        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()

        self.mock_load_model.assert_called_once_with(MODEL)

    def test_stop_recording_and_transcribe_caches_whisper_model_across_calls(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()
        self.mock_load_model.reset_mock()

        self.mock_input_stream_cls.return_value = MagicMock()
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()

        self.mock_load_model.assert_not_called()

    # --- load_stt_model ---

    def test_load_stt_model_raises_when_model_not_set(self):
        self.service.model = None

        with self.assertRaises(SttException):
            self.service.load_stt_model()

        self.mock_load_model.assert_not_called()

    def test_load_stt_model_loads_once_and_caches_across_calls(self):
        self.service.load_stt_model()
        self.service.load_stt_model()

        self.mock_load_model.assert_called_once_with(MODEL)

    # --- validate_settings ---

    def test_validate_settings_reports_issue_when_model_missing(self):
        new_settings = _make_settings(model="")

        issue = self.service.validate_settings(new_settings)

        self.assertIsNotNone(issue)
        self.assertEqual(issue.section, "stt")
        self.assertEqual(issue.field, "model")

    def test_validate_settings_returns_no_issues_when_model_present(self):
        new_settings = _make_settings(model=MODEL)

        issue = self.service.validate_settings(new_settings)

        self.assertIsNone(issue)

    # --- reload_service ---

    def test_reload_service_updates_model_from_settings_service(self):
        new_settings = _make_settings(model="base.en")
        self.settings_service.get_settings.return_value = new_settings

        self.service.reload_service()

        self.assertEqual(self.service.model, "base.en")

    def test_reload_service_updates_enabled_from_settings_service(self):
        new_settings = _make_settings(model=MODEL, enabled=False)
        self.settings_service.get_settings.return_value = new_settings

        self.service.reload_service()

        self.assertFalse(self.service.enabled)

    def test_reload_service_invalidates_cache_when_model_changes(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()
        self.assertIsNotNone(self.service.whisper_model)

        self.settings_service.get_settings.return_value = _make_settings(
            model="base.en"
        )
        self.service.reload_service()

        self.assertIsNone(self.service.whisper_model)

    def test_reload_service_invalidates_cache_when_enabled_changes(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()
        self.assertIsNotNone(self.service.whisper_model)

        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, enabled=False
        )
        self.service.reload_service()

        self.assertIsNone(self.service.whisper_model)

    def test_reload_service_keeps_cache_when_settings_unchanged(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()
        cached = self.service.whisper_model

        self.service.reload_service()  # same settings

        self.assertIs(self.service.whisper_model, cached)

    def test_reload_service_does_not_load_model_eagerly(self):
        self.settings_service.get_settings.return_value = _make_settings(
            model="base.en"
        )
        self.mock_load_model.reset_mock()

        self.service.reload_service()

        self.mock_load_model.assert_not_called()
        self.assertIsNone(self.service.whisper_model)

    def test_reload_service_sets_whisper_model_none_when_model_absent(self):
        self.settings_service.get_settings.return_value = _make_settings(model="")
        self.mock_load_model.reset_mock()

        self.service.reload_service()

        self.mock_load_model.assert_not_called()
        self.assertIsNone(self.service.whisper_model)

    # --- cold_start ---

    async def test_cold_start_yields_pending_status_first(self):
        # ColdStartStatus is mutated in place and re-yielded on completion, so
        # the pending status must be inspected right after this first yield -
        # collecting every yield into a list first would show the mutated,
        # already-completed object instead.
        first_status = await self.service.cold_start().__anext__()

        self.assertEqual(first_status.service, "stt")
        self.assertFalse(first_status.is_critical)
        self.assertFalse(first_status.completed)
        self.assertIsNone(first_status.message)

    async def test_cold_start_yields_completed_status_when_reload_and_model_load_succeed(  # noqa: E501
        self,
    ):
        statuses = [status async for status in self.service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertIsNone(last_status.message)
        self.mock_load_model.assert_called_once_with(MODEL)

    async def test_cold_start_skips_model_load_when_stt_disabled(self):
        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, enabled=False
        )
        self.mock_load_model.reset_mock()

        statuses = [status async for status in self.service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertIsNone(last_status.message)
        self.mock_load_model.assert_not_called()

    async def test_status_is_error_with_the_reason_when_whisper_cannot_load_at_cold_start(  # noqa: E501
        self,
    ):
        self.mock_load_model.side_effect = RuntimeError("No network, no cache")

        statuses = [status async for status in self.service.cold_start()]

        self.assertEqual(statuses[-1].message, "No network, no cache")
        self.assertEqual(
            await self._latest_status(),
            ServiceStatus(ServiceState.ERROR, "No network, no cache"),
        )

    async def test_cold_start_yields_error_message_when_model_load_fails(self):
        self.settings_service.get_settings.return_value = _make_settings(model="")

        statuses = [status async for status in self.service.cold_start()]

        last_status = statuses[-1]
        self.assertTrue(last_status.completed)
        self.assertEqual(
            last_status.message, "STT model is not set. Cannot load model."
        )

    # --- is_stt_enabled ---

    def test_is_stt_enabled_reflects_state(self):
        self.service.enabled = True
        self.assertTrue(self.service.is_stt_enabled())

        self.service.enabled = False
        self.assertFalse(self.service.is_stt_enabled())

    # --- get_stt_models ---

    def test_get_stt_models_returns_available_whisper_models(self):
        with patch(
            "edceleste.services.stt_service.whisper.available_models",
            return_value=["tiny.en", "base.en"],
        ):
            result = self.service.get_stt_models()

        self.assertEqual(result, ["tiny.en", "base.en"])

    # --- push-to-talk hotkey ---

    def test_reload_service_registers_hotkey_from_settings(self):
        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, hotkey="Key.f9"
        )

        self.service.reload_service()

        registered = self.hotkey_protocol.register_hotkey.call_args.args[0]
        self.assertEqual(registered.key_name, "Key.f9")
        self.assertEqual(registered.on_press, self.service.start_recording)
        self.assertEqual(registered.on_release, self.service.transcribe_in_background)

    def test_reload_service_registers_nothing_when_hotkey_is_none(self):
        self.service.reload_service()

        self.hotkey_protocol.register_hotkey.assert_not_called()
        self.hotkey_protocol.unregister_hotkey.assert_not_called()

    def test_reload_service_unregisters_old_key_before_registering_new_one(self):
        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, hotkey="Key.f9"
        )
        self.service.reload_service()
        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, hotkey="Key.f10"
        )

        self.service.reload_service()

        self.assertEqual(
            [call_made[0] for call_made in self.hotkey_protocol.mock_calls],
            ["register_hotkey", "unregister_hotkey", "register_hotkey"],
        )
        self.hotkey_protocol.unregister_hotkey.assert_called_once_with("Key.f9")
        last_registered = self.hotkey_protocol.register_hotkey.call_args.args[0]
        self.assertEqual(last_registered.key_name, "Key.f10")

    def test_reload_service_unregisters_key_when_hotkey_is_removed(self):
        self.settings_service.get_settings.return_value = _make_settings(
            model=MODEL, hotkey="Key.f9"
        )
        self.service.reload_service()
        self.settings_service.get_settings.return_value = _make_settings(model=MODEL)

        self.service.reload_service()

        self.hotkey_protocol.unregister_hotkey.assert_called_once_with("Key.f9")
        self.hotkey_protocol.register_hotkey.assert_called_once()

    # --- transcription in the background ---

    async def test_transcribe_in_background_runs_on_a_worker_thread(self):
        threads_used = []
        self.service.stop_recording_and_transcribe = lambda: threads_used.append(
            threading.current_thread()
        )
        consumer = self.service.consume_stt_queue()
        asyncio.create_task(anext(consumer))
        await asyncio.sleep(0)  # the consumer waits, the loop is known now

        self.service.transcribe_in_background()
        await asyncio.sleep(0.2)

        self.assertEqual(len(threads_used), 1)
        self.assertIsNot(threads_used[0], threading.current_thread())

    async def test_transcribe_in_background_puts_text_in_the_queue(self):
        consumer = self.service.consume_stt_queue()
        next_text = asyncio.create_task(anext(consumer))
        await asyncio.sleep(0)
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        self.service.transcribe_in_background()

        self.assertEqual(
            await asyncio.wait_for(next_text, timeout=5), "Turn on the engines"
        )

    def test_transcribe_in_background_stops_recording_when_loop_is_unknown(self):
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]

        self.service.transcribe_in_background()

        self.assertIsNone(self.service._recording_stream)
        self.mock_stream.stop.assert_called_once()

    async def test_transcribe_in_background_logs_the_error_of_the_transcription(self):
        self.service.stop_recording_and_transcribe = Mock(
            side_effect=SttException("No recording is in progress.")
        )
        consumer = self.service.consume_stt_queue()
        asyncio.create_task(anext(consumer))
        await asyncio.sleep(0)

        with self.assertLogs("edceleste.services.stt_service", level="ERROR"):
            self.service.transcribe_in_background()
            await asyncio.sleep(0.2)

    async def test_transcribe_in_background_puts_the_error_of_the_transcription_in_the_queue(  # noqa: E501
        self,
    ):
        whisper_error = RuntimeError("CUDA error")
        self.service.stop_recording_and_transcribe = Mock(side_effect=whisper_error)
        consumer = self.service.consume_stt_queue()
        next_item = asyncio.create_task(anext(consumer))
        await asyncio.sleep(0)

        with self.assertLogs("edceleste.services.stt_service", level="ERROR"):
            self.service.transcribe_in_background()
            item = await asyncio.wait_for(next_item, timeout=1)

        self.assertIs(item, whisper_error)

    # --- STT queue ---

    def _record_and_stop(self) -> None:
        self.service.start_recording()
        self.service._recorded_frames = [np.array([0.1, 0.2])]
        self.service.stop_recording_and_transcribe()

    async def test_consume_stt_queue_yields_texts_in_order(self):
        self.mock_whisper_model.transcribe.side_effect = [
            {"text": "one"},
            {"text": "two"},
        ]
        consumer = self.service.consume_stt_queue()
        first_text = asyncio.create_task(anext(consumer))
        await asyncio.sleep(0)  # the consumer waits, the loop is known now

        self._record_and_stop()
        self._record_and_stop()

        self.assertEqual(await first_text, "one")
        self.assertEqual(await anext(consumer), "two")
        await consumer.aclose()

    def test_text_is_handed_to_the_event_loop_thread_safely(self):
        # The text is made on a worker or pynput thread, an asyncio queue may
        # only be touched from the loop thread
        loop = Mock()
        self.service._app_loop = loop

        self._record_and_stop()

        loop.call_soon_threadsafe.assert_called_once_with(
            self.service._stt_queue.put_nowait, "Turn on the engines"
        )

    def test_text_is_dropped_and_logged_when_nobody_consumes_the_queue(self):
        with self.assertLogs("edceleste.services.stt_service", level="WARNING") as logs:
            self._record_and_stop()

        self.assertTrue(any("Nobody consumes" in line for line in logs.output))
        self.assertTrue(self.service._stt_queue.empty())

    async def test_transcribed_text_is_stripped_before_it_is_queued(self):
        self.mock_whisper_model.transcribe.return_value = {"text": "  deploy  "}
        consumer = self.service.consume_stt_queue()
        next_text = asyncio.create_task(anext(consumer))
        await asyncio.sleep(0)

        self._record_and_stop()

        self.assertEqual(await next_text, "deploy")
        await consumer.aclose()


if __name__ == "__main__":
    unittest.main()
