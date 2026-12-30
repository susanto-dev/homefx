"""Home card to synthetic viewing history, including interrupted corrections."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import EPISODE
from test_native_series import row
from tools.history_correction import HistoryView
from tools.skin_actions import CardTarget
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_history import SkinHistory
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_view import home_window
from resources.lib.trakt_actions import ActionResult


NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
MOVIE = HistoryView(4, 'movie', 52, (), True)
PLAYS = ((31, NOW - timedelta(days=2)), (37, NOW - timedelta(days=1)))
WATCHED = HistoryView(4, 'episode', 52, PLAYS, True)


class SkinHistoryTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name)
        self.sole = Mock(return_value=True)
        self.pick = Mock(return_value=0)
        self.confirm = Mock(return_value=True)
        self.read = Mock(return_value=MOVIE)
        self.record = Mock(return_value=ActionResult('confirmed', 'added'))
        self.home('viewer')

    def home(self, account):
        self.scope = account, 4
        show = EPISODE['show_trakt_id']
        items = (Title('movie', 52, 'Movie'), Title('show', show, 'Show'))
        self.catalogue = PlaylistCatalogue(*self.scope, [Playlist(5, 'List', account, True, items)],
                                           lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        window = home_window(self.rows, 201)
        self.movie = open_details(self.rows, window, 5, 'movie', 52)
        self.show = open_details(self.rows, window, 5, 'show', show)
        self.series = SeriesSnapshot(*self.scope, NOW, [row(EPISODE, True, 52)])
        self.choice = choose_episode(self.rows, self.show, lambda: self.series, lambda _: 0)

    def history(self, details=None, episode=None):
        target = CardTarget(self.rows, details or self.movie, episode)
        return SkinHistory(self.profile, target, sole_reporter=self.sole, read=self.read, record=self.record)

    def prompt(self, *args):
        return self.history(*args).prompt(self.pick, self.confirm, watched_at=NOW)

    def test_movie_mark_requires_explicit_confirmation_and_correct_account(self):
        self.confirm.return_value = False
        self.assertEqual(self.prompt(), 'cancelled')
        self.pick.assert_called_once_with('Movie #52', ('Mark watched',))
        self.record.assert_not_called()
        self.confirm.return_value = True
        self.assertEqual(self.prompt(), 'confirmed')
        self.assertTrue(all(call.args == ('viewer', 4, 'movie', 52) for call in self.read.call_args_list))
        account, intent = self.record.call_args.args
        self.assertEqual((account, intent.operation, intent.watched_at), ('viewer', 'mark_watched', NOW))

    def test_show_requires_episode_choice_and_removal_preserves_other_viewing(self):
        with self.assertRaises(PlaylistError):
            self.history(self.show)
        self.read.assert_not_called()
        self.read.return_value = WATCHED
        self.pick.side_effect = [2, 1]
        self.record.return_value = ActionResult('confirmed', 'removed')
        self.assertEqual(self.prompt(self.show, self.choice), 'still_watched')
        self.read.assert_called_with('viewer', 4, 'episode', 52)
        self.assertIn('stay watched', self.confirm.call_args.args[0])
        _, intent = self.record.call_args.args
        self.assertEqual((intent.kind, intent.trakt_id, intent.viewing_id), ('episode', 52, 31))

    def test_unrelated_or_incomplete_history_cannot_open_a_dialog(self):
        for mismatch in (WATCHED, replace(MOVIE, generation=5), replace(MOVIE, trakt_id=53),
                         replace(MOVIE, complete=False), None):
            self.read.return_value = mismatch
            self.assertEqual(self.prompt(), 'unavailable')
        self.pick.assert_not_called()
        self.record.assert_not_called()

    def test_replaced_episode_during_selection_cannot_reach_confirmation(self):
        def change(*_):
            self.series.series[0]['trakt_id'] = 72
            return 1
        self.read.return_value = WATCHED
        self.pick.side_effect = change
        self.assertEqual(self.prompt(self.show, self.choice), 'blocked')
        self.pick.assert_called_once()
        self.confirm.assert_not_called()
        self.record.assert_not_called()

    def test_account_switch_after_confirmation_blocks_recording(self):
        def change(_):
            self.scope = 'other', 4
            return True
        self.confirm.side_effect = change
        self.assertEqual(self.prompt(), 'blocked')
        self.confirm.assert_called_once()
        self.record.assert_not_called()

    def test_no_read_without_exclusive_reporter_or_record_after_losing_it(self):
        self.sole.return_value = 1
        self.assertEqual(self.prompt(), 'blocked')
        self.read.assert_not_called()
        self.sole.return_value = True

        def collision(_):
            self.sole.return_value = False
            return True
        self.confirm.side_effect = collision
        self.assertEqual(self.prompt(), 'blocked')
        self.record.assert_not_called()

    def restore_on_probe(self):
        # Returning to Home can restore exclusive reporting. It cannot
        # validate an earlier answer given while another reporter was active.
        self.sole.return_value = True
        return self.scope

    def test_return_to_home_cannot_restore_consent_for_mark_or_removal_retry(self):
        self.catalogue._probe = self.restore_on_probe

        def collision(_):
            self.sole.return_value = False
            return True

        self.confirm.side_effect = collision
        self.assertEqual(self.prompt(), 'blocked')
        self.record.assert_not_called()

        self.confirm.side_effect = None
        self.read.return_value = WATCHED
        self.pick.return_value = 1
        self.record.side_effect = [TimeoutError(), ActionResult('confirmed', 'removed')]
        self.assertEqual(self.prompt(self.show, self.choice), 'pending')
        self.assertEqual(self.history(self.show, self.choice).retry(collision), 'blocked')
        self.record.assert_called_once()
        self.assertEqual(self.history(self.show, self.choice).check(), 'unchanged')

    def test_return_to_home_cannot_accept_receipt_or_readback_after_reporter_loss(self):
        self.catalogue._probe = self.restore_on_probe
        observed = replace(MOVIE, plays=((19, NOW),))

        def record(*_):
            self.sole.return_value = False
            return ActionResult('confirmed', 'added')

        def read(*_):
            self.sole.return_value = False
            return observed

        self.record.side_effect = record
        self.assertEqual(self.prompt(), 'pending')
        self.read.side_effect = read
        self.assertEqual(self.history().check(), 'pending')
        self.read.side_effect = None
        self.read.return_value = observed
        self.assertEqual(self.history().check(), 'observed')
        self.assertEqual(self.history().check(), 'idle')
        self.record.assert_called_once()

    def test_restart_cannot_replay_mark_or_read_back_from_another_account_or_card(self):
        self.record.side_effect = TimeoutError()
        self.assertEqual(self.prompt(), 'pending')
        self.read.reset_mock()
        self.home('other')
        self.assertEqual(self.history().check(), 'stale')
        self.assertEqual(self.prompt(), 'stale')
        self.home('viewer')
        self.assertEqual(self.history(self.show, self.choice).check(), 'pending')
        self.assertEqual(self.prompt(self.show, self.choice), 'pending')
        self.read.assert_not_called()
        self.assertEqual(self.history().check(), 'unchanged')
        self.assertEqual(self.prompt(), 'pending')
        self.pick.assert_called_once()
        self.read.return_value = replace(MOVIE, plays=((19, NOW),))
        self.assertEqual(self.history().check(), 'observed')
        self.assertEqual(self.history().check(), 'idle')
        self.record.assert_called_once()

    def test_lost_access_during_undo_requires_readback_even_after_a_positive_receipt(self):
        def withdraw(*_):
            self.catalogue.revoke(5)
            return ActionResult('confirmed', 'removed')
        self.read.return_value = WATCHED
        self.pick.return_value = 1
        self.record.side_effect = withdraw
        self.assertEqual(self.prompt(self.show, self.choice), 'pending')
        self.home('viewer')
        self.read.return_value = replace(WATCHED, plays=PLAYS[:1])
        self.assertEqual(self.history(self.show, self.choice).check(), 'still_watched')
        self.record.assert_called_once()

    def test_final_probe_can_withdraw_episode_or_reporter_even_after_confirmation(self):
        self.read.return_value = WATCHED
        self.pick.return_value = 1
        counts = {}
        stop = None

        def probe():
            counts['probe'] += 1
            if counts['probe'] == stop:
                self.series.series[0]['trakt_id'] = 72
            return self.scope

        def series():
            counts['series'] += 1
            if counts['series'] == loss:
                self.sole.return_value = False
            return self.series

        def record(*_):
            counts['dispatch'] = counts['series']
            counts['last_probe'] = counts['probe']
            return ActionResult('confirmed', 'removed')

        def run():
            self.home('viewer')
            counts.update(probe=0, series=0)
            self.catalogue._probe = probe
            self.choice._read = series
            self.record.side_effect = record
            self.sole.return_value = True
            return self.prompt(self.show, self.choice)

        loss = None
        self.assertEqual(run(), 'still_watched')
        before, after, last_probe = counts['dispatch'], counts['series'], counts['last_probe']
        for loss, stop in ((before, None), (None, last_probe), (after, None)):
            self.record.reset_mock()
            self.assertEqual(run(), 'pending')
            self.assertEqual(self.record.call_count, int(loss == after))
            self.home('viewer')
            self.sole.return_value = True
            self.read.return_value = replace(WATCHED, plays=PLAYS[:1])
            self.assertEqual(self.history(self.show, self.choice).check(), 'still_watched')
            self.read.return_value = WATCHED
