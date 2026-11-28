import unittest

from pydantic import ValidationError

from edceleste.services.models.journal_event import KNOWN_EVENTS
from edceleste.services.models.settings_model import (
    DEFAULT_EDGE_VOICE,
    ChatterboxParamsModel,
    EdgeParamsModel,
    EventReactionModel,
    ExternalApisModel,
    GameActionsModel,
    LLMModel,
    PathModel,
    PocketParamsModel,
    SettingsModel,
    SttModel,
    TTSModel,
)


def _make_tts_model() -> TTSModel:
    return TTSModel(
        provider="edge",
        params=EdgeParamsModel(type="edge", voice="en-GB-SoniaNeural"),
        volume=1.0,
    )


class TestTTSModel(unittest.TestCase):
    def test_assigning_valid_volume_updates_the_field(self):
        tts_model = _make_tts_model()

        tts_model.volume = 0.5

        self.assertEqual(tts_model.volume, 0.5)

    def test_assigning_out_of_range_volume_raises_validation_error(self):
        tts_model = _make_tts_model()

        with self.assertRaises(ValidationError):
            tts_model.volume = 1.5

    def test_provider_defaults_to_edge_with_the_default_voice_when_keys_absent(self):
        tts_model = TTSModel(volume=1.0)

        self.assertEqual(tts_model.provider, "edge")
        self.assertIsInstance(tts_model.params, EdgeParamsModel)
        self.assertEqual(tts_model.params.voice, DEFAULT_EDGE_VOICE)

    def test_edge_params_are_picked_by_the_provider_type(self):
        tts_model = TTSModel.model_validate(
            {"provider": "edge", "params": {"voice": "en-US-AriaNeural"}, "volume": 1.0}
        )

        self.assertIsInstance(tts_model.params, EdgeParamsModel)
        self.assertEqual(tts_model.params.voice, "en-US-AriaNeural")

    def test_chatterbox_params_are_picked_by_the_provider_type(self):
        tts_model = TTSModel.model_validate(
            {
                "provider": "chatterbox",
                "params": {
                    "profile": "celeste-v3",
                    "exaggeration": 0.7,
                    "cfg_weight": 0.4,
                    "device": "cuda",
                },
                "volume": 1.0,
            }
        )

        self.assertEqual(tts_model.provider, "chatterbox")
        self.assertIsInstance(tts_model.params, ChatterboxParamsModel)
        self.assertEqual(tts_model.params.profile, "celeste-v3")
        self.assertEqual(tts_model.params.exaggeration, 0.7)
        self.assertEqual(tts_model.params.cfg_weight, 0.4)
        self.assertEqual(tts_model.params.device, "cuda")

    def test_chatterbox_params_use_defaults_for_optional_knobs(self):
        params = ChatterboxParamsModel(type="chatterbox", profile="celeste-v3")

        self.assertEqual(params.exaggeration, 0.5)
        self.assertEqual(params.cfg_weight, 0.5)
        self.assertEqual(params.device, "auto")
        self.assertTrue(params.nano)

    def test_chatterbox_params_reject_unknown_device(self):
        with self.assertRaises(ValidationError):
            ChatterboxParamsModel(type="chatterbox", profile="celeste-v3", device="tpu")

    def test_chatterbox_params_reject_out_of_range_cfg_weight(self):
        with self.assertRaises(ValidationError):
            ChatterboxParamsModel(
                type="chatterbox", profile="celeste-v3", cfg_weight=1.5
            )

    def test_chatterbox_params_reject_out_of_range_exaggeration(self):
        with self.assertRaises(ValidationError):
            ChatterboxParamsModel(
                type="chatterbox", profile="celeste-v3", exaggeration=-0.1
            )

    def test_edge_params_reject_keys_of_another_provider(self):
        with self.assertRaises(ValidationError):
            TTSModel.model_validate(
                {
                    "provider": "edge",
                    "params": {"voice": "en-US-AriaNeural", "nano": True},
                    "volume": 1.0,
                }
            )

    def test_chatterbox_params_reject_keys_of_another_provider(self):
        with self.assertRaises(ValidationError):
            TTSModel.model_validate(
                {
                    "provider": "chatterbox",
                    "params": {"profile": "celeste-v3", "voice": "en-US-AriaNeural"},
                    "volume": 1.0,
                }
            )

    def test_pocket_params_are_picked_by_the_provider_type(self):
        tts_model = TTSModel.model_validate(
            {
                "provider": "pocket",
                "params": {"profile": "celeste-v3"},
                "volume": 1.0,
            }
        )

        self.assertEqual(tts_model.provider, "pocket")
        self.assertIsInstance(tts_model.params, PocketParamsModel)
        self.assertEqual(tts_model.params.profile, "celeste-v3")

    def test_pocket_params_reject_keys_of_another_provider(self):
        with self.assertRaises(ValidationError):
            TTSModel.model_validate(
                {
                    "provider": "pocket",
                    "params": {"profile": "celeste-v3", "device": "cpu"},
                    "volume": 1.0,
                }
            )

    def test_pocket_params_need_a_profile(self):
        with self.assertRaises(ValidationError):
            TTSModel.model_validate({"provider": "pocket", "params": {}, "volume": 1.0})

    def test_an_unknown_provider_is_still_rejected(self):
        with self.assertRaises(ValidationError):
            TTSModel.model_validate(
                {
                    "provider": "pocket-tts",
                    "params": {"profile": "celeste-v3"},
                    "volume": 1.0,
                }
            )

    def test_model_dump_of_pocket_params_has_only_the_profile(self):
        tts_model = TTSModel.model_validate(
            {"provider": "pocket", "params": {"profile": "celeste-v3"}, "volume": 1.0}
        )

        self.assertEqual(tts_model.model_dump()["params"], {"profile": "celeste-v3"})

    def test_assigning_invalid_value_to_a_params_field_raises_validation_error(self):
        params = ChatterboxParamsModel(type="chatterbox", profile="celeste-v3")

        with self.assertRaises(ValidationError):
            params.cfg_weight = 2.0

    def test_assigning_valid_value_to_a_params_field_updates_it(self):
        params = ChatterboxParamsModel(type="chatterbox", profile="celeste-v3")

        params.cfg_weight = 0.2

        self.assertEqual(params.cfg_weight, 0.2)

    def test_model_dump_has_no_type_key_inside_params(self):
        edge_dump = _make_tts_model().model_dump()
        chatterbox_dump = TTSModel.model_validate(
            {
                "provider": "chatterbox",
                "params": {"profile": "celeste-v3"},
                "volume": 1.0,
            }
        ).model_dump()

        self.assertNotIn("type", edge_dump["params"])
        self.assertNotIn("type", chatterbox_dump["params"])
        self.assertEqual(edge_dump["provider"], "edge")
        self.assertEqual(chatterbox_dump["provider"], "chatterbox")

    def test_ship_effect_is_on_when_the_key_is_absent(self):
        tts_model = TTSModel.model_validate(
            {
                "provider": "edge",
                "params": {"voice": "en-GB-SoniaNeural"},
                "volume": 1.0,
            }
        )

        self.assertIs(tts_model.ship_effect, True)

    def test_ship_effect_round_trips_through_model_dump(self):
        tts_model = _make_tts_model()
        tts_model.ship_effect = False

        dumped = tts_model.model_dump()
        loaded = TTSModel.model_validate(dumped)

        self.assertIs(dumped["ship_effect"], False)
        self.assertIs(loaded.ship_effect, False)

    def test_play_ship_replies_is_on_when_the_key_is_absent(self):
        tts_model = TTSModel.model_validate(
            {
                "provider": "edge",
                "params": {"voice": "en-GB-SoniaNeural"},
                "volume": 1.0,
            }
        )

        self.assertIs(tts_model.play_ship_replies, True)

    def test_play_ship_replies_round_trips_through_model_dump(self):
        tts_model = _make_tts_model()
        tts_model.play_ship_replies = False

        dumped = tts_model.model_dump()
        loaded = TTSModel.model_validate(dumped)

        self.assertIs(dumped["play_ship_replies"], False)
        self.assertIs(loaded.play_ship_replies, False)

    def test_an_old_voice_lab_block_in_the_config_is_ignored(self):
        tts_model = TTSModel.model_validate(
            {
                "provider": "edge",
                "params": {"voice": "en-GB-SoniaNeural"},
                "volume": 1.0,
                "voice_lab": {"enabled": False, "clarity": 0.9},
            }
        )

        self.assertIs(tts_model.ship_effect, True)
        self.assertNotIn("voice_lab", tts_model.model_dump())


class TestSttModel(unittest.TestCase):
    def test_enabled_defaults_to_true_when_key_absent(self):
        stt_model = SttModel(model="tiny.en")

        self.assertTrue(stt_model.enabled)

    def test_enabled_round_trips_through_model_dump(self):
        stt_model = SttModel(model="tiny.en", enabled=False)

        dumped = stt_model.model_dump()

        self.assertEqual(
            dumped,
            {
                "enabled": False,
                "model": "tiny.en",
                "input_device": None,
                "hotkey": None,
            },
        )
        self.assertEqual(SttModel.model_validate(dumped), stt_model)


class TestInstinctSettings(unittest.TestCase):
    def test_config_without_instinct_loads_with_instinct_off(self):
        old_llm_config = {
            "provider": {"type": "openrouter", "model": "anthropic/claude-haiku-4.5"},
            "system_prompt": "sp",
            "user_prompt": "",
        }

        llm_model = LLMModel.model_validate(old_llm_config)

        self.assertFalse(llm_model.instinct.enabled)
        self.assertEqual(llm_model.provider.model, "anthropic/claude-haiku-4.5")

    def test_a_key_that_instinct_does_not_have_is_ignored(self):
        llm_model = LLMModel.model_validate(
            {
                "system_prompt": "",
                "instinct": {"enabled": True, "device": "cuda"},
            }
        )

        self.assertTrue(llm_model.instinct.enabled)


class TestLLMModelPrompts(unittest.TestCase):
    def test_config_without_user_prompt_loads(self):
        llm_model = LLMModel.model_validate({"system_prompt": "sp"})

        self.assertEqual(llm_model.system_prompt, "sp")

    def test_old_config_with_user_prompt_still_loads(self):
        llm_model = LLMModel.model_validate(
            {"system_prompt": "sp", "user_prompt": "up"}
        )

        self.assertEqual(llm_model.system_prompt, "sp")
        self.assertNotIn("user_prompt", llm_model.model_dump())


class TestGameActionsModel(unittest.TestCase):
    def test_enabled_defaults_to_false(self):
        game_actions_model = GameActionsModel()

        self.assertFalse(game_actions_model.enabled)

    def test_enabled_round_trips_through_model_dump(self):
        game_actions_model = GameActionsModel(enabled=True)

        dumped = game_actions_model.model_dump()

        self.assertEqual(dumped, {"enabled": True})
        self.assertEqual(GameActionsModel.model_validate(dumped), game_actions_model)

    def test_settings_model_defaults_game_actions_to_disabled_when_key_absent(self):
        settings = SettingsModel(**_base_settings_kwargs())

        self.assertFalse(settings.game_actions.enabled)


class TestExternalApisModel(unittest.TestCase):
    def test_enabled_defaults_to_false(self):
        self.assertFalse(ExternalApisModel().enabled)

    def test_enabled_round_trips_through_model_dump(self):
        external_apis_model = ExternalApisModel(enabled=True)

        dumped = external_apis_model.model_dump()

        self.assertEqual(dumped, {"enabled": True})
        self.assertEqual(ExternalApisModel.model_validate(dumped), external_apis_model)

    def test_settings_model_defaults_external_apis_to_disabled_when_key_absent(self):
        settings = SettingsModel(**_base_settings_kwargs())

        self.assertFalse(settings.external_apis.enabled)


def _base_settings_kwargs() -> dict:
    return dict(
        paths=PathModel(journal_path="C:/j", keybindings_path="C:/k"),
        tts=TTSModel(voice="en-GB-SoniaNeural", volume=1.0),
        llm=LLMModel(api_key="sk-ant-test", system_prompt="prompt"),
        stt=SttModel(model="tiny.en"),
    )


class TestSettingsModelEventReaction(unittest.TestCase):
    def test_default_event_reaction_only_load_game_enabled(self):
        settings = SettingsModel(**_base_settings_kwargs())
        event_reactions = settings.event_reactions.reactions

        self.assertTrue(event_reactions["LoadGame"])
        self.assertEqual(set(event_reactions), {event.value for event in KNOWN_EVENTS})
        other_events = {
            key: value for key, value in event_reactions.items() if key != "LoadGame"
        }
        self.assertTrue(all(value is False for value in other_events.values()))

    def test_explicit_full_mapping_is_preserved_unchanged(self):
        full_mapping = {event.value: event.value == "FSDJump" for event in KNOWN_EVENTS}

        settings = SettingsModel(
            **_base_settings_kwargs(),
            event_reactions={"reactions": full_mapping},
        )

        self.assertEqual(settings.event_reactions.reactions, full_mapping)

    def test_partial_mapping_fills_missing_known_events_with_false(self):
        settings = SettingsModel(
            **_base_settings_kwargs(),
            event_reactions={"reactions": {"FSDJump": True}},
        )
        event_reactions = settings.event_reactions.reactions

        self.assertTrue(event_reactions["FSDJump"])
        self.assertFalse(event_reactions["LoadGame"])
        self.assertEqual(set(event_reactions), {event.value for event in KNOWN_EVENTS})

    def test_unknown_event_key_is_stripped_from_event_reaction_mapping(self):
        settings = SettingsModel(
            **_base_settings_kwargs(),
            event_reactions={"reactions": {"NotARealEvent": True, "FSDJump": True}},
        )
        event_reactions = settings.event_reactions.reactions

        self.assertNotIn("NotARealEvent", event_reactions)
        self.assertTrue(event_reactions["FSDJump"])
        self.assertEqual(set(event_reactions), {event.value for event in KNOWN_EVENTS})

    def test_direct_validator_call_rejects_non_dict_input(self):
        # Pydantic's own dict[str, bool] field-type check rejects non-dict
        # input before this "after" validator ever runs, so the isinstance
        # guard inside it is unreachable through the public SettingsModel(...)
        # constructor. Calling the validator classmethod directly is the only
        # way to exercise that guard clause.
        with self.assertRaises(ValueError) as ctx:
            EventReactionModel.prepare_potentially_malformed_events_and_validate(
                ["not", "a", "dict"]
            )

        self.assertIn("must be a dictionary", str(ctx.exception))

    def test_constructing_with_non_dict_event_reaction_raises_pydantic_validation_error(
        self,
    ):
        with self.assertRaises(ValidationError):
            SettingsModel(
                **_base_settings_kwargs(), event_reactions=["not", "a", "dict"]
            )


class TestSttModelHotkey(unittest.TestCase):
    def test_hotkey_defaults_to_none_for_old_config(self):
        stt_model = SttModel.model_validate({"model": "tiny.en", "enabled": True})

        self.assertIsNone(stt_model.hotkey)

    def test_hotkey_keeps_the_saved_pynput_name(self):
        stt_model = SttModel(model="tiny.en", hotkey="Key.f9")

        dumped = stt_model.model_dump()

        self.assertEqual(dumped["hotkey"], "Key.f9")
        self.assertEqual(SttModel.model_validate(dumped).hotkey, "Key.f9")


if __name__ == "__main__":
    unittest.main()
