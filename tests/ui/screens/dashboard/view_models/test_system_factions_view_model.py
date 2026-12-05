import unittest

from edceleste.services.models.game_models import ActiveFactionStateModel
from edceleste.ui.screens.dashboard.view_models.system_factions_view_model import (
    NO_FACTIONS_MESSAGE,
    NO_SYSTEM_MESSAGE,
    FactionRowViewModel,
    SystemFactionsViewModel,
    readable_game_name,
)
from tests.projection.test_system_factions_projection import make_faction
from tests.use_cases.dashboard.game_stats_fixtures import make_system_snapshot


def make_row(**faction_overrides) -> FactionRowViewModel:
    return FactionRowViewModel.from_faction(make_faction(**faction_overrides), "")


def active_states(*state_names: str) -> list[ActiveFactionStateModel]:
    return [ActiveFactionStateModel(State=name) for name in state_names]


class TestSystemFactionsViewModel(unittest.TestCase):
    def test_unknown_system_shows_no_data(self):
        view_model = SystemFactionsViewModel.from_snapshot(
            make_system_snapshot(is_system_known=False, factions=(make_faction(),))
        )

        self.assertEqual(view_model.header, "")
        self.assertEqual(view_model.message, NO_SYSTEM_MESSAGE)
        self.assertEqual(view_model.rows, ())

    def test_system_without_factions_shows_no_factions(self):
        view_model = SystemFactionsViewModel.from_snapshot(
            make_system_snapshot(
                allegiance="", government="None", population=0, factions=()
            )
        )

        self.assertEqual(view_model.message, NO_FACTIONS_MESSAGE)
        self.assertEqual(
            view_model.header, "ALLEGIANCE - · GOVERNMENT - · POPULATION 0"
        )
        self.assertEqual(view_model.rows, ())

    def test_header_names_allegiance_government_and_population(self):
        view_model = SystemFactionsViewModel.from_snapshot(
            make_system_snapshot(factions=(make_faction(),))
        )

        self.assertEqual(
            view_model.header,
            "ALLEGIANCE Independent · GOVERNMENT Cooperative · POPULATION 14 182 335",
        )
        self.assertEqual(view_model.message, "")

    def test_rows_are_sorted_by_influence_highest_first(self):
        view_model = SystemFactionsViewModel.from_snapshot(
            make_system_snapshot(
                factions=(
                    make_faction(Name="Small", Influence=0.1),
                    make_faction(Name="Big", Influence=0.6),
                    make_faction(Name="Middle", Influence=0.3),
                )
            )
        )

        self.assertEqual(
            [row.name for row in view_model.rows], ["Big", "Middle", "Small"]
        )

    def test_influence_fraction_becomes_percent(self):
        row = make_row(Influence=0.108652)

        self.assertAlmostEqual(row.influence_percent, 10.8652)
        self.assertEqual(row.influence_text, "10.9%")

    def test_only_the_controlling_faction_is_marked(self):
        view_model = SystemFactionsViewModel.from_snapshot(
            make_system_snapshot(
                controlling_faction_name="Ruler",
                factions=(make_faction(Name="Ruler"), make_faction(Name="Other")),
            )
        )

        self.assertEqual(
            {row.name: row.is_controlling for row in view_model.rows},
            {"Ruler": True, "Other": False},
        )

    def test_war_and_civil_war_get_the_war_role_even_next_to_boom(self):
        for war_state in ("War", "CivilWar"):
            with self.subTest(war_state=war_state):
                row = make_row(ActiveStates=active_states("Boom", war_state))

                self.assertEqual(row.state_role, "war")

    def test_boom_gets_the_boom_role(self):
        row = make_row(FactionState="Boom")

        self.assertEqual(row.state_role, "boom")
        self.assertEqual(row.state, "Boom")

    def test_active_states_win_over_faction_state(self):
        row = make_row(
            FactionState="Boom", ActiveStates=active_states("Expansion", "CivilWar")
        )

        self.assertEqual(row.state, "Expansion, Civil War")
        self.assertEqual(row.state_role, "war")

    def test_reputation_sign_decides_the_role(self):
        cases = (
            (-12.5, "-12.5", "negative"),
            (8.01, "+8.0", "positive"),
            (0.0, "0.0", ""),
        )
        for reputation, expected_text, expected_role in cases:
            with self.subTest(reputation=reputation):
                row = make_row(MyReputation=reputation)

                self.assertEqual(row.reputation, expected_text)
                self.assertEqual(row.reputation_role, expected_role)

    def test_journal_names_are_split_into_words(self):
        cases = (
            ("CivilWar", "Civil War"),
            ("PilotsFederation", "Pilots Federation"),
            ("Prison Colony", "Prison Colony"),
            ("None", "-"),
            ("", "-"),
            (None, "-"),
        )
        for game_name, expected in cases:
            with self.subTest(game_name=game_name):
                self.assertEqual(readable_game_name(game_name), expected)


if __name__ == "__main__":
    unittest.main()
