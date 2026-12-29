"""Manual removal retries after reopening a fabricated Video list."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call

from widget_fixtures import WidgetDirectoryFixture
from test_widget_history import MOVIE, NOW, PLAYS
from tools.list_origin import ListOrigin
from tools.widget_history import WidgetHistory
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget
from resources.lib.trakt_actions import ActionResult
from resources.lib.trakt_auth import TokenSet


BASELINE = replace(MOVIE, plays=PLAYS)


class WidgetRetryTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.journal = Path(folder.name)
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.sole = Mock(return_value=True)
        self.read = Mock(return_value=BASELINE)
        self.record = Mock(side_effect=[TimeoutError(), ActionResult('confirmed', 'removed')])
        self.confirm = Mock(return_value=True)

    def open_movie(self, account='synthetic-a'):
        source = WidgetSource(4, lambda: False, lambda: 4, account=account)
        origin = ListOrigin(self.ref, self.reopen().widget_list_page(self.ref, 1), 0)
        return WidgetHistory(self.journal, WidgetTarget(source, origin), sole_reporter=self.sole,
                             read=self.read, record=self.record)

    def interrupted(self, choices=(1,)):
        result = self.open_movie().prompt(Mock(side_effect=choices), lambda _: True, watched_at=NOW)
        self.assertEqual(result, 'pending')
        self.read.reset_mock()
        return self.open_movie()

    def test_separate_consent_and_fresh_read_for_same_selected_play(self):
        history = self.interrupted((2, 1))
        self.assertEqual(history.check(), 'unchanged')
        self.assertEqual(history.retry(None), 'invalid')
        self.assertEqual(history.retry(lambda _: 1), 'cancelled')
        self.record.assert_called_once()
        self.read.reset_mock()

        def approve(message):
            self.assertIn('Try again?', message)
            self.assertIn('Remove selected viewing #11 for Movie #10', message)
            self.assertIn('stay watched', message)
            self.read.assert_called_once()
            self.assertEqual(history.check(), 'busy')
            self.assertEqual(history.retry(self.confirm), 'busy')
            return True

        self.assertEqual(history.retry(approve), 'still_watched')
        self.assertEqual(self.read.call_args_list, [call('synthetic-a', 4, 'movie', 10)] * 2)
        self.assertEqual(self.record.call_args_list, [self.record.call_args] * 2)
        self.assertEqual(self.record.call_args.args[1].viewing_id, 11)
        self.assertEqual(self.open_movie().retry(self.confirm), 'idle')
        self.confirm.assert_not_called()

    def test_mark_never_retried(self):
        history = self.interrupted((0,))
        self.assertEqual(history.retry(self.confirm), 'unchanged')
        self.confirm.assert_not_called()
        self.record.assert_called_once()

    def test_changed_or_ambiguous_readback_and_already_observed_removal(self):
        history = self.interrupted()
        for view in (replace(BASELINE, complete=False), replace(MOVIE, plays=PLAYS + PLAYS),
                     replace(MOVIE, plays=PLAYS + ((13, NOW),)), replace(BASELINE, trakt_id=20)):
            self.read.return_value = view
            self.assertEqual(history.retry(self.confirm), 'pending')
        self.read.return_value = replace(MOVIE, plays=PLAYS[:1])
        self.assertEqual(history.retry(self.confirm), 'still_watched')
        self.confirm.assert_not_called()
        self.record.assert_called_once()

    def test_wrong_account_or_title_never_reads_private_history(self):
        history = self.interrupted()
        self.assertEqual(self.open_movie('synthetic-b').retry(self.confirm), 'stale')
        self.items[0]['movie']['ids']['trakt'] = 99
        self.assertEqual(self.open_movie().retry(self.confirm), 'pending')
        self.sole.return_value = False
        self.assertEqual(history.retry(self.confirm), 'stale')
        self.read.assert_not_called()
        self.confirm.assert_not_called()
        self.record.assert_called_once()

    def test_login_replaced_while_confirming(self):
        history = self.interrupted()

        def switch(_):
            self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
            return True

        self.assertEqual(history.retry(switch), 'blocked')
        self.read.assert_called_once()
        self.record.assert_called_once()

    def test_final_read_rechecks_history_and_exclusive_ownership(self):
        history = self.interrupted()
        self.read.side_effect = [BASELINE, replace(MOVIE, plays=PLAYS + ((13, NOW),))]
        self.assertEqual(history.retry(self.confirm), 'blocked')

        def withdraw(*_):
            self.sole.return_value = False
            return BASELINE

        def approve(_):
            self.read.side_effect = withdraw
            return True

        self.read.side_effect = None
        self.confirm.side_effect = approve
        self.assertEqual(history.retry(self.confirm), 'blocked')
        self.assertEqual(self.confirm.call_count, 2)
        self.assertEqual(self.read.call_count, 4)
        self.record.assert_called_once()
        self.read.side_effect = None
        self.sole.return_value = True
        self.assertEqual(history.check(), 'unchanged')
