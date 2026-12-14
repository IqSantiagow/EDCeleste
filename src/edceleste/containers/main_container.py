import httpx
from dependency_injector import containers, providers

from edceleste.adapters.tools.edsm_tools import EdsmTools
from edceleste.adapters.tools.perform_game_action import PerformGameAction
from edceleste.adapters.tools.routines.plot_route_routine import PlotRouteRoutine
from edceleste.adapters.tools.routines.request_docking_routine import (
    RequestDockingRoutine,
)
from edceleste.adapters.tools.spansh_tools import SpanshTools
from edceleste.adapters.tools.tool_register import ToolRegister
from edceleste.services.event_bus import EventBus
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.routine_runner import RoutineRunner
from edceleste.services.event_reactions_service import EventReactionsService
from edceleste.services.game_state_service import GameStateService
from edceleste.services.game_watcher_service import GameWatcherService
from edceleste.services.decision_model_download_service import (
    DecisionModelDownloadService,
)
from edceleste.services.game_window import GameWindow
from edceleste.services.hotkey_service import HotkeyService
from edceleste.services.instinct_service import InstinctService
from edceleste.services.keybinds_service import KeybindService
from edceleste.services.llm_service import LLMService
from edceleste.services.stt_service import SttService
from edceleste.services.speaker_service import SpeakerService
from edceleste.services.tts_service import TTSService
from edceleste.services.settings_service import SettingsService
from edceleste.ui.screens.app.app_header_repository import AppHeaderRepository
from edceleste.ui.screens.settings.settings_repository import SettingsRepository
from edceleste.ui.screens.system_check.system_check_repository import (
    SystemCheckRepository,
)
from edceleste.ui.screens.dashboard.ed_dashboard_repository import EdDashboardRepository
from edceleste.use_cases.dashboard.send_pilot_message_use_case import (
    SendPilotMessageUseCase,
)
from edceleste.use_cases.app.stream_app_header_stats_usecase import (
    StreamAppHeaderStatsUseCase,
)
from edceleste.use_cases.app.stream_service_statuses_usecase import (
    StreamServiceStatusesUseCase,
)
from edceleste.use_cases.dashboard.stream_flight_and_drive_stats_use_case import (
    StreamFlightAndDriveStatsUseCase,
)
from edceleste.use_cases.dashboard.stream_journal_events_usecase import (
    StreamJournalEventsUseCase,
)
from edceleste.use_cases.dashboard.stream_llm_responses_use_case import (
    StreamLLMResponsesUseCase,
)
from edceleste.use_cases.dashboard.stream_navigation_stats_use_case import (
    StreamNavigationStatsUseCase,
)
from edceleste.use_cases.dashboard.stream_ship_stats_use_case import (
    StreamShipStatsUseCase,
)
from edceleste.use_cases.dashboard.stream_station_market_use_case import (
    StreamStationMarketUseCase,
)
from edceleste.use_cases.dashboard.stream_ship_card_use_case import (
    StreamShipCardUseCase,
)
from edceleste.use_cases.dashboard.stream_system_factions_use_case import (
    StreamSystemFactionsUseCase,
)
from edceleste.use_cases.settings.analyze_voice_sample_use_case import (
    AnalyzeVoiceSampleUseCase,
)
from edceleste.use_cases.settings.clone_voice_use_case import CloneVoiceUseCase
from edceleste.use_cases.settings.get_available_device_use_case import (
    GetAvailableDeviceUseCase,
)
from edceleste.use_cases.settings.get_available_voice_profiles_use_case import (
    GetAvailableVoiceProfilesUseCase,
)
from edceleste.use_cases.settings.fetch_llm_model_names_use_case import (
    FetchLlmModelNamesUseCase,
)
from edceleste.use_cases.settings.cancel_instinct_download_use_case import (
    CancelInstinctDownloadUseCase,
)
from edceleste.use_cases.settings.download_instinct_model_use_case import (
    DownloadInstinctModelUseCase,
)
from edceleste.use_cases.settings.get_instinct_download_size_use_case import (
    GetInstinctDownloadSizeUseCase,
)
from edceleste.use_cases.settings.get_instinct_status_use_case import (
    GetInstinctStatusUseCase,
)
from edceleste.use_cases.settings.find_llm_connection_error_use_case import (
    FindLlmConnectionErrorUseCase,
)
from edceleste.use_cases.settings.get_settings_use_case import GetSettingsUseCase
from edceleste.use_cases.settings.get_stt_models_use_case import GetSttModelsUseCase
from edceleste.use_cases.settings.get_stt_input_devices_use_case import (
    GetSttInputDevicesUseCase,
)
from edceleste.use_cases.settings.get_tts_voices_use_case import GetTTSVoicesUseCase
from edceleste.use_cases.settings.play_audio_file_use_case import PlayAudioFileUseCase
from edceleste.use_cases.settings.play_voice_test_use_case import (
    PlayVoiceTestUseCase,
)
from edceleste.use_cases.settings.play_sample_voice_use_case import (
    PlaySampleVoiceUseCase,
)
from edceleste.use_cases.settings.preview_voice_sample_use_case import (
    PreviewVoiceSampleUseCase,
)
from edceleste.use_cases.settings.remove_voice_profile_use_case import (
    RemoveVoiceProfileUseCase,
)
from edceleste.use_cases.settings.rename_voice_profile_use_case import (
    RenameVoiceProfileUseCase,
)
from edceleste.use_cases.settings.settings_get_keybinds_use_case import (
    SettingsGetKeybindsUseCase,
)
from edceleste.use_cases.settings.settings_load_keybinds_use_case import (
    SettingsLoadKeybindsUseCase,
)
from edceleste.use_cases.dashboard.stream_stt_transcriptions_use_case import (
    StreamSttTranscriptionsUseCase,
)
from edceleste.use_cases.dashboard.stt_start_recording_use_case import (
    SttStartRecordingUseCase,
)
from edceleste.use_cases.dashboard.stt_stop_recording_use_case import (
    SttStopRecordingUseCase,
)
from edceleste.use_cases.dashboard.get_stt_enabled_use_case import GetSttEnabledUseCase
from edceleste.use_cases.settings.update_settings_use_case import UpdateSettingsUseCase
from edceleste.use_cases.system_check.system_check_use_case import SystemCheckUseCase


# Every module with an @inject default taken from this container. A module
# missing here gets the Provide marker instead of the real object. main() and
# the e2e tests both wire this list, test_wired_modules.py keeps it complete.
MODULES_USING_PROVIDE = [
    "edceleste.ui.ui_app",
    "edceleste.ui.screens.app.widgets.app_header",
    "edceleste.ui.screens.dashboard.widgets.ship_log.widget_station_market",
    "edceleste.ui.screens.dashboard.widgets.ship_log.widget_system_card",
    "edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_card",
    "edceleste.ui.screens.dashboard.widgets.ship_log.widget_ship_card_summary",
    "edceleste.ui.screens.settings.widgets.stt.widget_stt_container",
    "edceleste.ui.screens.settings.widgets.system_prompts.widget_system_prompts_container",  # noqa: E501
    "edceleste.ui.screens.settings.widgets.tts.voice_clone_modal_screen",
    "edceleste.ui.screens.settings.widgets.tts.widget_edge_tts_settings_vertical",
    "edceleste.ui.screens.settings.widgets.tts.widget_voice_profiles_vertical",
    "edceleste.ui.screens.settings.widgets.tts.widget_voice_test_button",
]


def _build_loaded_settings_service() -> SettingsService:
    """Reads config.yaml the first time the container resolves
    settings_service, because other providers (journal_path, keybinds_path)
    need the settings while they are built. A missing or broken config.yaml
    raises here (see SettingsService.load_settings) and the app does not
    start."""
    settings_service = SettingsService()
    settings_service.load_settings()
    return settings_service


class Container(containers.DeclarativeContainer):
    # -----CONFIG-----
    config = providers.Configuration()

    # -----TOOLS-----

    settings_service = providers.Singleton(_build_loaded_settings_service)

    event_bus = providers.Singleton(EventBus)

    game_watcher_service = providers.Singleton(
        GameWatcherService,
        journal_path=settings_service.provided.get_settings.call().paths.journal_path,
        event_bus=event_bus,
        settings_service=settings_service,
    )

    game_state_service = providers.Singleton(GameStateService, event_bus=event_bus)

    game_window = providers.Singleton(GameWindow)

    keybinds_service = providers.Singleton(
        KeybindService,
        keybinds_path=(
            settings_service.provided.get_settings.call().paths.keybindings_path
        ),
        event_bus=event_bus,
        settings_service=settings_service,
        game_window=game_window,
    )

    request_docking_routine = providers.Singleton(
        RequestDockingRoutine,
        keybinds_service=keybinds_service,
        game_state_service=game_state_service,
    )

    plot_route_routine = providers.Singleton(
        PlotRouteRoutine,
        keybinds_service=keybinds_service,
        game_state_service=game_state_service,
    )

    routine_runner = providers.Singleton(
        RoutineRunner,
        routines=providers.Dict(
            {
                RoutineName.REQUEST_DOCKING: request_docking_routine,
                RoutineName.PLOT_ROUTE: plot_route_routine,
            }
        ),
    )

    hotkey_service = providers.Singleton(HotkeyService)

    perform_game_action = providers.Singleton(
        PerformGameAction,
        keybind_service=keybinds_service,
        settings_service=settings_service,
        game_state_protocol=game_state_service,
        routine_runner=routine_runner,
    )

    edsm_http_client_factory = providers.Object(httpx.AsyncClient)
    edsm_tools = providers.Singleton(
        EdsmTools,
        client_factory=edsm_http_client_factory,
        settings_service=settings_service,
        game_state_protocol=game_state_service,
    )

    spansh_http_client_factory = providers.Object(httpx.AsyncClient)
    spansh_tools = providers.Singleton(
        SpanshTools,
        client_factory=spansh_http_client_factory,
        settings_service=settings_service,
        game_state_protocol=game_state_service,
    )

    # ----- MCP------
    mcps = providers.List(
        perform_game_action,
        edsm_tools,
        spansh_tools,
    )

    tool_register = providers.Singleton(ToolRegister, groups=mcps)

    llm_service = providers.Singleton(
        LLMService,
        event_bus=event_bus,
        settings_service=settings_service,
        tool_register=tool_register,
    )

    decision_model_download_service = providers.Singleton(DecisionModelDownloadService)

    instinct_service = providers.Singleton(
        InstinctService,
        settings_service=settings_service,
        download_service=decision_model_download_service,
        keybinds_protocol=keybinds_service,
        game_state_protocol=game_state_service,
        perform_game_action=perform_game_action,
    )

    speaker_service = providers.Singleton(SpeakerService)

    tts_service = providers.Singleton(
        TTSService,
        event_bus=event_bus,
        settings_service=settings_service,
        speaker_protocol=speaker_service,
    )

    stt_service = providers.Singleton(
        SttService,
        settings_service=settings_service,
        hotkey_protocol=hotkey_service,
        speaker_protocol=speaker_service,
        routine_runner_protocol=routine_runner,
    )

    event_reactions_service = providers.Singleton(
        EventReactionsService,
        event_bus=event_bus,
        settings_service=settings_service,
    )

    # -----USE CASES-----

    stream_app_header_stats_use_case = providers.Factory(
        StreamAppHeaderStatsUseCase, game_state_protocol=game_state_service
    )

    stream_service_statuses_use_case = providers.Factory(
        StreamServiceStatusesUseCase,
        llm_status=llm_service,
        tts_status=speaker_service,
        mic_status=stt_service,
        journal_status=game_watcher_service,
    )

    stream_journal_events_use_case = providers.Factory(
        StreamJournalEventsUseCase, game_state_protocol=game_state_service
    )

    stream_navigation_stats_use_case = providers.Factory(
        StreamNavigationStatsUseCase, game_state_protocol=game_state_service
    )

    stream_flight_and_drive_stats_use_case = providers.Factory(
        StreamFlightAndDriveStatsUseCase, game_state_protocol=game_state_service
    )

    stream_ship_stats_use_case = providers.Factory(
        StreamShipStatsUseCase, game_state_protocol=game_state_service
    )

    stream_station_market_use_case = providers.Factory(
        StreamStationMarketUseCase, game_state_protocol=game_state_service
    )

    stream_ship_card_use_case = providers.Factory(
        StreamShipCardUseCase, game_state_protocol=game_state_service
    )

    stream_system_factions_use_case = providers.Factory(
        StreamSystemFactionsUseCase, game_state_protocol=game_state_service
    )

    send_pilot_message_use_case = providers.Factory(
        SendPilotMessageUseCase,
        instinct_protocol=instinct_service,
        llm_protocol=llm_service,
        tts_protocol=tts_service,
        speaker_protocol=speaker_service,
    )

    stream_llm_responses_use_case = providers.Factory(
        StreamLLMResponsesUseCase, llm_protocol=llm_service
    )

    stt_start_recording_use_case = providers.Factory(
        SttStartRecordingUseCase, stt_protocol=stt_service
    )

    stt_stop_recording_use_case = providers.Factory(
        SttStopRecordingUseCase, stt_protocol=stt_service
    )

    get_stt_enabled_use_case = providers.Factory(
        GetSttEnabledUseCase, stt_protocol=stt_service
    )

    stream_stt_transcriptions_use_case = providers.Factory(
        StreamSttTranscriptionsUseCase, stt_protocol=stt_service
    )

    settings_load_keybinds_use_case = providers.Factory(
        SettingsLoadKeybindsUseCase, keybinds_protocol=keybinds_service
    )

    settings_get_keybinds_use_case = providers.Factory(
        SettingsGetKeybindsUseCase, keybinds_protocol=keybinds_service
    )

    update_settings_use_case = providers.Factory(
        UpdateSettingsUseCase,
        tts_service=tts_service,
        stt_service=stt_service,
        game_watcher_service=game_watcher_service,
        keybinds_service=keybinds_service,
        llm_service=llm_service,
        instinct_service=instinct_service,
        event_reactions_service=event_reactions_service,
        settings_service=settings_service,
    )

    get_settings_use_case = providers.Factory(
        GetSettingsUseCase, settings_protocol=settings_service
    )

    get_tts_voices_use_case = providers.Factory(
        GetTTSVoicesUseCase, tts_protocol=tts_service
    )

    fetch_llm_model_names_use_case = providers.Factory(
        FetchLlmModelNamesUseCase, llm_protocol=llm_service
    )

    find_llm_connection_error_use_case = providers.Factory(
        FindLlmConnectionErrorUseCase, llm_protocol=llm_service
    )

    get_instinct_status_use_case = providers.Factory(
        GetInstinctStatusUseCase, instinct_protocol=instinct_service
    )

    get_instinct_download_size_use_case = providers.Factory(
        GetInstinctDownloadSizeUseCase, instinct_protocol=instinct_service
    )

    download_instinct_model_use_case = providers.Factory(
        DownloadInstinctModelUseCase, instinct_protocol=instinct_service
    )

    cancel_instinct_download_use_case = providers.Factory(
        CancelInstinctDownloadUseCase, instinct_protocol=instinct_service
    )

    clone_voice_use_case = providers.Factory(
        CloneVoiceUseCase, voice_cloning_protocol=tts_service
    )

    get_available_voice_profiles_use_case = providers.Factory(
        GetAvailableVoiceProfilesUseCase, voice_cloning_protocol=tts_service
    )

    remove_voice_profile_use_case = providers.Factory(
        RemoveVoiceProfileUseCase, voice_cloning_protocol=tts_service
    )

    rename_voice_profile_use_case = providers.Factory(
        RenameVoiceProfileUseCase, voice_cloning_protocol=tts_service
    )

    play_sample_voice_use_case = providers.Factory(
        PlaySampleVoiceUseCase, voice_cloning_protocol=tts_service
    )

    play_audio_file_use_case = providers.Factory(
        PlayAudioFileUseCase, voice_cloning_protocol=tts_service
    )

    play_voice_test_use_case = providers.Factory(
        PlayVoiceTestUseCase, voice_test_protocol=tts_service
    )

    analyze_voice_sample_use_case = providers.Factory(
        AnalyzeVoiceSampleUseCase, voice_cloning_protocol=tts_service
    )

    preview_voice_sample_use_case = providers.Factory(
        PreviewVoiceSampleUseCase, voice_cloning_protocol=tts_service
    )

    get_available_device_use_case = providers.Factory(
        GetAvailableDeviceUseCase, device_detection_protocol=tts_service
    )

    get_stt_models_use_case = providers.Factory(
        GetSttModelsUseCase, stt_protocol=stt_service
    )

    get_stt_input_devices_use_case = providers.Factory(
        GetSttInputDevicesUseCase, stt_protocol=stt_service
    )

    system_check_use_case = providers.Factory(
        SystemCheckUseCase,
        services=providers.Dict(
            settings=settings_service,
            game_watcher=game_watcher_service,
            keybinds=keybinds_service,
            llm=llm_service,
            llm__instinct=instinct_service,
            tts=tts_service,
            stt=stt_service,
            event_reactions=event_reactions_service,
        ),
    )

    # -----REPOSITORIES-----
    ed_dashboard_repository = providers.Singleton(
        EdDashboardRepository,
        stream_journal_events_usecase=stream_journal_events_use_case,
        send_pilot_message_usecase=send_pilot_message_use_case,
        stream_llm_responses_usecase=stream_llm_responses_use_case,
        stt_start_recording_usecase=stt_start_recording_use_case,
        stt_stop_recording_usecase=stt_stop_recording_use_case,
        get_stt_enabled_usecase=get_stt_enabled_use_case,
        stream_stt_transcriptions_usecase=stream_stt_transcriptions_use_case,
        stream_navigation_stats_usecase=stream_navigation_stats_use_case,
        stream_flight_and_drive_stats_usecase=stream_flight_and_drive_stats_use_case,
        stream_ship_stats_usecase=stream_ship_stats_use_case,
        stream_station_market_usecase=stream_station_market_use_case,
        stream_system_factions_usecase=stream_system_factions_use_case,
        stream_ship_card_usecase=stream_ship_card_use_case,
    )

    settings_repository = providers.Singleton(
        SettingsRepository,
        settings_load_keybinds_use_case=settings_load_keybinds_use_case,
        settings_get_keybinds_use_case=settings_get_keybinds_use_case,
        update_settings_use_case=update_settings_use_case,
        get_settings_use_case=get_settings_use_case,
        get_tts_voices_use_case=get_tts_voices_use_case,
        fetch_llm_model_names_use_case=fetch_llm_model_names_use_case,
        find_llm_connection_error_use_case=find_llm_connection_error_use_case,
        get_instinct_status_use_case=get_instinct_status_use_case,
        get_instinct_download_size_use_case=get_instinct_download_size_use_case,
        download_instinct_model_use_case=download_instinct_model_use_case,
        cancel_instinct_download_use_case=cancel_instinct_download_use_case,
        get_stt_models_use_case=get_stt_models_use_case,
        get_stt_input_devices_use_case=get_stt_input_devices_use_case,
        clone_voice_use_case=clone_voice_use_case,
        get_available_voice_profiles_use_case=get_available_voice_profiles_use_case,
        remove_voice_profile_use_case=remove_voice_profile_use_case,
        rename_voice_profile_use_case=rename_voice_profile_use_case,
        play_sample_voice_use_case=play_sample_voice_use_case,
        play_audio_file_use_case=play_audio_file_use_case,
        play_voice_test_use_case=play_voice_test_use_case,
        analyze_voice_sample_use_case=analyze_voice_sample_use_case,
        preview_voice_sample_use_case=preview_voice_sample_use_case,
        get_available_device_use_case=get_available_device_use_case,
    )
    system_check_repository = providers.Singleton(
        SystemCheckRepository, system_check_use_case=system_check_use_case
    )

    app_header_repository = providers.Singleton(
        AppHeaderRepository,
        stream_app_header_stats_usecase=stream_app_header_stats_use_case,
        stream_service_statuses_usecase=stream_service_statuses_use_case,
    )
