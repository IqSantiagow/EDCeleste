from collections.abc import AsyncGenerator

from edceleste.ui.screens.dashboard.view_models.game_stats_view_model import (
    FlightAndDriveViewModel,
    NavigationStatsViewModel,
    ShipStatsViewModel,
)
from edceleste.ui.screens.dashboard.view_models.journal_log_view_model import (
    JournalLogViewModel,
)
from edceleste.ui.screens.dashboard.view_models.ship_card_view_model import (
    ShipCardViewModel,
)
from edceleste.use_cases.dashboard.send_pilot_message_use_case import (
    SendPilotMessageUseCase,
)
from edceleste.use_cases.dashboard.stream_flight_and_drive_stats_use_case import (
    StreamFlightAndDriveStatsUseCase,
)
from edceleste.use_cases.dashboard.stream_journal_events_usecase import (
    StreamJournalEventsUseCase,
)
from edceleste.use_cases.dashboard.stream_llm_responses_use_case import (
    CommsStreamItem,
    StreamLLMResponsesUseCase,
)
from edceleste.use_cases.dashboard.stream_navigation_stats_use_case import (
    StreamNavigationStatsUseCase,
)
from edceleste.use_cases.dashboard.stream_ship_card_use_case import (
    StreamShipCardUseCase,
)
from edceleste.use_cases.dashboard.stream_ship_stats_use_case import (
    StreamShipStatsUseCase,
)
from edceleste.use_cases.dashboard.stream_station_market_use_case import (
    StreamStationMarketUseCase,
)
from edceleste.ui.screens.dashboard.view_models.station_market_view_model import (
    StationMarketViewModel,
)
from edceleste.use_cases.dashboard.stream_system_factions_use_case import (
    StreamSystemFactionsUseCase,
)
from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    SystemFactionsViewModel,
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


class EdDashboardRepository:
    def __init__(
        self,
        stream_journal_events_usecase: StreamJournalEventsUseCase,
        send_pilot_message_usecase: SendPilotMessageUseCase,
        stream_llm_responses_usecase: StreamLLMResponsesUseCase,
        stt_start_recording_usecase: SttStartRecordingUseCase,
        stt_stop_recording_usecase: SttStopRecordingUseCase,
        get_stt_enabled_usecase: GetSttEnabledUseCase,
        stream_stt_transcriptions_usecase: StreamSttTranscriptionsUseCase,
        stream_navigation_stats_usecase: StreamNavigationStatsUseCase,
        stream_flight_and_drive_stats_usecase: StreamFlightAndDriveStatsUseCase,
        stream_ship_stats_usecase: StreamShipStatsUseCase,
        stream_station_market_usecase: StreamStationMarketUseCase,
        stream_system_factions_usecase: StreamSystemFactionsUseCase,
        stream_ship_card_usecase: StreamShipCardUseCase,
    ) -> None:
        """The dashboard's only way to the services. Every method below just
        calls one use case, so the widgets never know a use case or a
        service."""
        self.stream_journal_events_usecase = stream_journal_events_usecase
        self.send_pilot_message_usecase = send_pilot_message_usecase
        self.stream_llm_responses_usecase = stream_llm_responses_usecase
        self.stt_start_recording_usecase = stt_start_recording_usecase
        self.stt_stop_recording_usecase = stt_stop_recording_usecase
        self.get_stt_enabled_usecase = get_stt_enabled_usecase
        self.stream_stt_transcriptions_usecase = stream_stt_transcriptions_usecase
        self.stream_navigation_stats_usecase = stream_navigation_stats_usecase
        self.stream_flight_and_drive_stats_usecase = (
            stream_flight_and_drive_stats_usecase
        )
        self.stream_ship_stats_usecase = stream_ship_stats_usecase
        self.stream_station_market_usecase = stream_station_market_usecase
        self.stream_system_factions_usecase = stream_system_factions_usecase
        self.stream_ship_card_usecase = stream_ship_card_usecase

    def stream_journal_events(self) -> AsyncGenerator[JournalLogViewModel, None]:
        """Never ends. One ship log row for every new journal event, older
        events are not replayed. DashboardScreen is the only reader."""
        return self.stream_journal_events_usecase()

    def send_pilot_message(self, message: str) -> None:
        """Returns at once. Instinct may press the key the pilot asked for,
        otherwise the message goes to the LLM queue. Either way the reply comes
        later out of stream_llm_responses(). Needs a running event loop."""
        self.send_pilot_message_usecase(message)

    def stream_llm_responses(self) -> AsyncGenerator[CommsStreamItem, None]:
        """Never ends. Gives LLMStatus items (thinking / idle) and COMMS
        messages for every queued request. Must have only one reader, the
        DashboardScreen worker, because it empties the LLM queue."""
        return self.stream_llm_responses_usecase()

    def start_recording(self) -> None:
        """Opens the microphone and returns at once. Raises SttException when
        STT is disabled or a recording already runs."""
        self.stt_start_recording_usecase()

    def stop_recording_and_transcribe(self) -> None:
        """Stops the microphone AND transcribes the audio, so it is slow and
        blocking. Returns nothing, the spoken text comes out of
        stream_stt_transcriptions(). Raises SttException when no recording
        runs."""
        self.stt_stop_recording_usecase()

    def stream_stt_transcriptions(self) -> AsyncGenerator[str | Exception, None]:
        """Never ends. Gives every spoken text, from the mic button or from the
        hotkey, and the error of every hotkey transcription that failed. Must
        have only one reader, the comms input worker, because it empties the
        STT queue."""
        return self.stream_stt_transcriptions_usecase()

    def is_stt_enabled(self) -> bool:
        """The STT service's in-memory flag, the settings file is not read."""
        return self.get_stt_enabled_usecase()

    def stream_navigation_stats(self) -> AsyncGenerator[NavigationStatsViewModel, None]:
        """Never ends. The current stats at once, then fresh ones after every
        Status.json or Market.json event. Read by WidgetNavigationStats."""
        return self.stream_navigation_stats_usecase()

    def stream_flight_and_drive_stats(
        self,
    ) -> AsyncGenerator[FlightAndDriveViewModel, None]:
        """Never ends. The current stats at once, then fresh ones after every
        Status.json or Market.json event. Read by WidgetFlightAndDriveStats."""
        return self.stream_flight_and_drive_stats_usecase()

    def stream_ship_stats(self) -> AsyncGenerator[ShipStatsViewModel, None]:
        """Never ends. The current stats at once, then fresh ones after every
        Status.json or Market.json event. Read by WidgetShipStats."""
        return self.stream_ship_stats_usecase()

    def stream_station_market(self) -> AsyncGenerator[StationMarketViewModel, None]:
        """Never ends. The current market card at once, then a new one only
        after docking, undocking, Location or a new Market.json. Read by
        WidgetStationMarket."""
        return self.stream_station_market_usecase()

    def stream_system_factions(
        self,
    ) -> AsyncGenerator[SystemFactionsViewModel, None]:
        """Never ends. The current SYS card at once, then a new one only after
        FSDJump or Location. Read by WidgetSystemCard."""
        return self.stream_system_factions_usecase()

    def stream_ship_card(self) -> AsyncGenerator[ShipCardViewModel, None]:
        """Never ends. The current SHIP card at once, then a new one only after
        Loadout, Repair, RepairAll, ModulesInfo.json or Cargo.json. Read by
        WidgetShipCard and WidgetShipCardSummary."""
        return self.stream_ship_card_usecase()
