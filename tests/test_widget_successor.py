"""A fresh explicit episode choice must preserve the saved route and exact pair."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, call

from test_native_next import NEXT
from test_native_playback import EPISODE
from test_native_series import row
from test_widget_next import NOW, SHOW
from tools.episode_origin import EpisodeOrigin
from tools.widget_next import WidgetNext, WidgetSeries


def selected(identity, ident, guard, *, source='a', show='b', mode='aired_unwatched'):
    item = dict(row(identity, False, ident), id=f'trakt:episode:{ident}', show_trakt_id=identity['show_trakt_id'])
    route = source * 64, show * 64, identity['season'], mode
    return EpisodeOrigin(route, dict(items=[item], guard=guard, unsupported_count=0), 0)


class WidgetSuccessorTests(TestCase):
    def setUp(self):
        self.original_guard = Mock(return_value=None)
        self.new_guard = Mock(return_value=None)
        self.original = selected(EPISODE, 31, self.original_guard)
        self.new = selected(NEXT, 32, self.new_guard)
        self.snapshot = WidgetSeries(4, NOW, [row(EPISODE, True, 31), row(NEXT, False, 32)],
                                     Mock(return_value=None))
        self.fresh = replace(self.snapshot, rows=[r.copy() for r in self.snapshot.rows],
                             guard=Mock(return_value=None))
        self.read = Mock(return_value=self.snapshot)

    def propose(self):
        proposal = WidgetNext(self.original, 4, NEXT, 32, self.read)
        self.read.return_value = self.snapshot
        self.assertTrue(proposal.rows(SHOW))
        self.read.reset_mock()
        self.read.return_value = self.fresh
        return proposal

    def test_preflight_rejects_other_routes_without_reading_or_consuming(self):
        proposal = self.propose()
        self.assertFalse(proposal.candidate(selected(NEXT, 32, self.new_guard, show='d')))
        self.assertFalse(proposal.candidate(selected(NEXT, 33, self.new_guard)))
        self.assertTrue(proposal.candidate(self.new))
        self.read.assert_not_called()
        self.assertTrue(proposal.matches(self.new))
        self.assertFalse(proposal.candidate(self.new))
        self.read.assert_called_once_with(SHOW)

    def test_cross_season_choice_consumes_one_read_and_retains_latest_revision(self):
        proposal = self.propose()
        nested = []

        def read(show):
            nested.append(proposal.matches(self.new))
            nested.append(proposal.rows(show))
            return self.fresh

        self.read.side_effect = read
        self.assertTrue(proposal.matches(self.new))
        self.assertEqual(nested, [False, None])
        self.assertTrue(proposal.retained())
        self.fresh.guard.return_value = False
        self.assertFalse(proposal.retained())
        self.fresh.guard.return_value = None
        self.assertFalse(proposal.matches(self.new))
        self.assertEqual(self.read.call_args_list, [call(SHOW)])

    def test_same_season_explicit_selection_with_all_filter_is_also_one_use(self):
        successor = dict(EPISODE, episode=EPISODE['episode'] + 1)
        origin = selected(EPISODE, 31, self.original_guard, mode='all')
        choice = selected(successor, 32, self.new_guard, mode='all')
        self.snapshot.rows[1] = row(successor, False, 32)
        proposal = WidgetNext(origin, 4, successor, 32, self.read)
        self.assertTrue(proposal.rows(SHOW))
        self.assertTrue(proposal.matches(choice))
        self.assertFalse(proposal.matches(choice))
        self.assertIsNone(proposal.rows(SHOW))
        self.assertEqual(self.read.call_count, 2)

    def test_wrong_route_filter_coordinates_or_id_retire_without_reading(self):
        for candidate in (None, self.original, selected(NEXT, 32, self.new_guard, source='c'),
                          selected(NEXT, 32, self.new_guard, show='d'),
                          selected(NEXT, 32, self.new_guard, mode='all'),
                          selected(dict(NEXT, show_trakt_id=SHOW + 1), 32, self.new_guard),
                          selected(dict(NEXT, season=4), 32, self.new_guard),
                          selected(dict(NEXT, episode=2), 32, self.new_guard),
                          selected(NEXT, 33, self.new_guard)):
            proposal = self.propose()
            self.assertFalse(proposal.matches(candidate))
            self.assertFalse(proposal.matches(self.new))
            self.assertFalse(proposal.retained())
            self.read.assert_not_called()

    def test_no_prior_evidence_or_withdrawn_revision_never_opens_series(self):
        proposal = WidgetNext(self.original, 4, NEXT, 32, self.read)
        self.assertFalse(proposal.matches(self.new))
        self.assertIsNone(proposal.rows(SHOW))
        self.read.assert_not_called()
        proposal = self.propose()
        self.snapshot.guard.return_value = False
        self.assertFalse(proposal.matches(self.new))
        self.read.assert_not_called()

    def test_policy_checks_after_view_guards_before_and_after_read(self):
        policy = Mock(return_value=True)
        proposal = self.propose()
        self.new_guard.side_effect = lambda: setattr(policy, 'return_value', 1)
        self.assertFalse(proposal.matches(self.new, policy=policy))
        self.read.assert_not_called()
        self.new_guard.side_effect = None
        proposal = self.propose()
        policy.side_effect = [True, False]
        self.assertFalse(proposal.matches(self.new, policy=policy))
        self.assertFalse(proposal.matches(self.new))
        self.read.assert_called_once_with(SHOW)

    def test_access_loss_during_read_rejects_either_view(self):
        for guard in (self.original_guard, self.new_guard):
            original = selected(EPISODE, 31, self.original_guard)
            target = selected(NEXT, 32, self.new_guard)
            self.original = original
            proposal = self.propose()

            def revoke(show):
                guard.return_value = False
                return self.fresh

            self.read.side_effect = revoke
            self.assertFalse(proposal.matches(target))
            guard.return_value = None
            self.read.side_effect = None
            self.assertIsNone(proposal.rows(SHOW))
            self.read.assert_called_once_with(SHOW)

    def test_late_candidate_view_probe_can_veto_old_or_new_series_revision(self):
        for snapshot in (self.snapshot, self.fresh):
            proposal = self.propose()

            def revise():
                if self.read.called:
                    snapshot.guard.return_value = False

            self.new_guard.side_effect = revise
            self.assertFalse(proposal.matches(self.new))
            self.assertFalse(proposal.retained())
            self.read.assert_called_once_with(SHOW)
            snapshot.guard.return_value = None

    def test_replaced_provider_id_or_changed_generation_never_recovers_by_retry(self):
        for snapshot in (replace(self.fresh, generation=5),
                         replace(self.fresh, rows=[row(EPISODE, True, 31), row(NEXT, False, 33)])):
            proposal = self.propose()
            self.read.return_value = snapshot
            self.assertFalse(proposal.matches(self.new))
            self.read.return_value = self.fresh
            self.assertFalse(proposal.matches(self.new))
            self.read.assert_called_once_with(SHOW)
