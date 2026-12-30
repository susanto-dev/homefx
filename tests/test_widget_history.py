"""R3 exact-viewing corrections from guarded synthetic Video selections."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from widget_fixtures import WidgetDirectoryFixture
from tools.episode_origin import EpisodeOrigin
from tools.history_correction import HistoryView
from tools.list_origin import ListOrigin
from tools.reporting_restart import ReportingRestart
from tools.widget_history import WidgetHistory
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget
from resources.lib.trakt_actions import ActionResult
from resources.lib.trakt_auth import TokenSet


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
MOVIE = HistoryView(4, 'movie', 10, (), True)
PLAYS = ((11, NOW - timedelta(days=2)), (12, NOW - timedelta(days=1)))
EPISODE = HistoryView(4, 'episode', 103, PLAYS, True)


class WidgetHistoryTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.journal = Path(folder.name)
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.source_menu = self.menu()
        self.sole = Mock(return_value=True)
        self.read = Mock(return_value=MOVIE)
        self.record = Mock(return_value=ActionResult('confirmed', 'added'))
        self.pick = Mock(return_value=0)
        self.confirm = Mock(return_value=True)

    @staticmethod
    def menu(account='synthetic-a'):
        return WidgetSource(4, lambda: False, lambda: 4, account=account)

    def history(self, target):
        return WidgetHistory(self.journal, target, sole_reporter=self.sole, read=self.read, record=self.record)

    def movie(self, source=None):
        origin = ListOrigin(self.ref, self.reopen().widget_list_page(self.ref, 1), 0)
        return self.history(WidgetTarget(source or self.source_menu, origin))

    def episode(self):
        data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        route = data.ref, data.item, 1, 'aired_unwatched'
        origin = EpisodeOrigin(route, data.library.widget_episodes(*route), 0)
        return self.history(WidgetTarget(self.menu('synthetic-account'), origin))

    def prompt(self, history):
        return history.prompt(self.pick, self.confirm, watched_at=NOW)

    def test_unbound_view_is_rejected_and_cancel_never_records(self):
        with self.assertRaises(ValueError):
            self.history(ListOrigin(self.ref, self.library.widget_list(self.ref), 0))
        self.read.assert_not_called()
        history = self.movie()
        self.calls.clear()
        self.confirm.return_value = False
        self.assertEqual(self.prompt(history), 'cancelled')
        self.pick.assert_called_once_with('Movie #10', ('Mark watched',))
        self.confirm.assert_called_once()
        self.record.assert_not_called()
        self.assertEqual(self.calls, [])

    def test_unknown_mark_after_restart_requires_matching_account_and_exact_delta(self):
        self.record.side_effect = TimeoutError('private')
        self.assertEqual(self.prompt(self.movie()), 'pending')
        account, intent = self.record.call_args.args
        self.assertEqual((account, intent.kind, intent.trakt_id, intent.watched_at), ('synthetic-a', 'movie', 10, NOW))
        self.read.reset_mock()
        self.read.side_effect = TimeoutError()
        other = self.movie(self.menu('other'))
        self.assertEqual(other.check(), 'stale')
        self.assertEqual(self.prompt(other), 'stale')
        reopened = self.movie(self.menu())
        self.assertEqual(self.prompt(reopened), 'pending')
        self.read.assert_not_called()
        self.read.side_effect = None
        self.assertEqual(reopened.check(), 'unchanged')
        self.assertEqual(self.prompt(reopened), 'pending')
        self.pick.assert_called_once()
        self.read.return_value = replace(MOVIE, plays=PLAYS)
        self.assertEqual(reopened.check(), 'pending')
        self.read.return_value = replace(MOVIE, plays=((19, NOW),))
        self.assertEqual(reopened.check(), 'observed')
        self.assertEqual(reopened.check(), 'idle')
        self.record.assert_called_once()

    def test_exact_episode_viewing_removed_without_touching_show_or_other_play(self):
        self.read.return_value = EPISODE
        self.pick.side_effect = [2, 1]
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(self.episode()), 'pending')
        self.read.assert_called_with('synthetic-account', 4, 'episode', 103)
        self.assertIn('stay watched', self.confirm.call_args.args[0])
        account, intent = self.record.call_args.args
        self.assertEqual((account, intent.kind, intent.trakt_id, intent.viewing_id),
                         ('synthetic-account', 'episode', 103, 11))
        self.read.return_value = replace(EPISODE, plays=PLAYS[:1])
        self.assertEqual(self.episode().check(), 'pending')
        self.read.return_value = replace(EPISODE, plays=PLAYS[1:])
        self.assertEqual(self.episode().check(), 'still_watched')
        self.record.assert_called_once()

    def test_changed_list_during_confirmation_blocks_mark_and_nested_dialog(self):
        history = self.movie()
        nested = []

        def withdraw(_):
            nested.append(history.check())
            nested.append(self.prompt(history))
            self.reopen().select_lists([])
            return True

        self.confirm.side_effect = withdraw
        self.assertEqual(self.prompt(history), 'blocked')
        self.assertEqual(nested, ['busy', 'busy'])
        self.record.assert_not_called()

    def test_login_replacement_after_record_preserves_pending_journal(self):
        def replace_login(*_):
            self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
            return ActionResult('confirmed', 'added')

        history = self.movie()
        self.record.side_effect = replace_login
        self.assertEqual(self.prompt(history), 'pending')
        self.assertEqual(history.check(), 'stale')
        self.record.assert_called_once()
        self.assertEqual(ReportingRestart(self.journal, lambda: ('synthetic-a', 4)).recovery(), 'pending')

    def test_first_baseline_read_cannot_start_a_competing_completion_report(self):
        reporting = ReportingRestart(self.journal, lambda: ('synthetic-a', 4))
        sink = Mock(return_value=True)
        nested = []

        def read(*_):
            if not nested:
                nested.append(reporting._deliver(4, lambda: True, sink, lambda: True))
            return MOVIE

        self.read.side_effect = read
        self.pick.return_value = -1
        self.assertEqual(self.prompt(self.movie()), 'cancelled')
        self.assertEqual(nested, ['pending'])
        sink.assert_not_called()
        self.assertEqual(reporting.recovery(), 'idle')

    def test_pending_completion_report_blocks_history_dialog(self):
        reporting = ReportingRestart(self.journal, lambda: ('synthetic-a', 4))
        self.assertEqual(reporting._deliver(4, lambda: True, lambda: False, lambda: True), 'pending')
        self.read.side_effect = TimeoutError()
        self.assertEqual(self.prompt(self.movie()), 'blocked')
        self.read.assert_not_called()
        self.pick.assert_not_called()
        self.record.assert_not_called()

    def test_last_target_guard_cannot_disclose_history_after_reporter_loss(self):
        probes = []
        entered = []
        self.pick.side_effect = lambda *_: entered.append(len(probes)) or -1

        def run(limit):
            view = self.reopen().widget_list(self.ref)
            guard = view['guard']
            probes.clear()

            def probe():
                guard()
                probes.append(None)
                if len(probes) == limit:
                    self.sole.return_value = False

            view['guard'] = probe
            origin = ListOrigin(self.ref, view, 0)
            return self.prompt(self.history(WidgetTarget(self.source_menu, origin)))

        self.assertEqual(run(None), 'cancelled')
        self.assertEqual(run(entered[0]), 'blocked')
        self.pick.assert_called_once()
        self.confirm.assert_not_called()
        self.record.assert_not_called()

    def test_generation_change_during_last_saved_view_check_hides_history_picker(self):
        generation = 4
        source = WidgetSource(4, lambda: False, lambda: generation, account='synthetic-a')
        origin = ListOrigin(self.ref, self.reopen().widget_list(self.ref), 0)
        history = self.history(WidgetTarget(source, origin))
        guard = origin._guard
        entered = []

        def switch():
            nonlocal generation
            guard()
            if entered and probe.call_count == entered[0]:
                generation += 1

        origin._guard = probe = Mock(side_effect=switch)
        self.pick.side_effect = lambda *_: entered.append(probe.call_count) or -1
        self.assertEqual(self.prompt(history), 'cancelled')
        probe.reset_mock()
        self.assertEqual(self.prompt(history), 'blocked')
        self.pick.assert_called_once()
        self.confirm.assert_not_called()
        self.record.assert_not_called()

    def test_withdrawal_during_last_owner_check_hides_history_picker(self):
        self.check_withdrawal('_current', 4)

    def test_last_cancellation_check_cannot_share_a_withdrawn_title(self):
        self.check_withdrawal('_cancelled', False)

    def check_withdrawal(self, field, answer):
        history = self.movie()
        calls = []
        entered = []

        def run(limit):
            calls.clear()

            def probe():
                calls.append(None)
                if len(calls) == limit:
                    self.preferences.save('synthetic-a', [])
                return answer

            setattr(self.source_menu, field, probe)
            return self.prompt(history)

        self.pick.side_effect = lambda *_: entered.append(len(calls)) or -1
        self.assertEqual(run(None), 'cancelled')
        self.assertNotEqual(run(entered[0]), 'cancelled')
        self.pick.assert_called_once()
        self.confirm.assert_not_called()
        self.record.assert_not_called()
