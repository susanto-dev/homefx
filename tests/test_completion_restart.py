"""Synthetic completion responses across process loss, account switches and corrections."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_history_restart import TITLE
from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from test_native_series_offer import rows
from tools.completion_next import review_and_offer
from tools.completion_review import CompletionReview
from tools.history_restart import HistoryRestart
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.reporting_restart import ReportingRestart


class CompletionRestartTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.account = 'synthetic-viewer'
        self.player = RecordingPlayer()
        self.outcome = Mock(return_value='scrobble')
        self.unchanged = Mock(return_value=True)
        self.read = Mock(return_value=rows())
        self.prompt = Mock(return_value=True)
        self.history = replace(TITLE, generation=4)
        self.read_history = Mock(return_value=self.history)
        self.confirm = Mock(return_value=True)
        self.manual = Mock(side_effect=TimeoutError())
        self.restart()

    def corrections(self):
        return HistoryRestart(self.path, lambda: (self.account, 4), lambda: True,
                              self.read_history, self.manual)

    def undo(self):
        return self.corrections().choose(self.history, 'undo_latest', self.confirm)

    def restart(self):
        self.checkpoint = ReportingRestart(self.path, lambda: (self.account, 4))
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4, playing_file=lambda: FIXTURE)
        self.review = CompletionReview(self.session, exclusive=lambda: True, played_through=lambda *_: True,
                                       unmodified=self.unchanged, outcome=self.outcome, restart=self.checkpoint)
        self.assertEqual(self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        callbacks = self.session.callbacks
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.report(), ('recorded', False))
        self.assertEqual(callbacks.sample(80, 100)(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)

    def report(self):
        return review_and_offer(self.review, self.session.current, NEXT, self.read, self.prompt)

    def assert_no_replay(self):
        self.restart()
        self.assertEqual(self.checkpoint.recovery(), 'pending')
        self.assertEqual(self.report(), ('pending', False))
        self.outcome.assert_called_once()
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_reader_replacement_in_final_check_retires_unsent_marker(self):
        def replace_reader(*_):
            self.session._playing_file = lambda: FIXTURE
            return True

        self.review._before_submit = replace_reader
        self.assertEqual(self.report(), ('unverified', False))
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.outcome.assert_not_called()
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_player_replacement_in_outcome_keeps_pending_marker(self):
        def retire(*_):
            self.session._player = RecordingPlayer()
            return 'scrobble'

        self.outcome.side_effect = retire
        self.assertEqual(self.report(), ('pending', False))
        self.assert_no_replay()

    def test_interrupted_outcome_sees_durable_marker_before_process_loss(self):
        observed = []

        def lost(*_):
            observed.append(self.checkpoint.recovery())
            raise SystemExit

        self.outcome.side_effect = lost
        with self.assertRaises(SystemExit):
            self.report()
        self.assertEqual(observed, ['pending'])
        self.assert_no_replay()

    def test_unknown_response_blocks_next_on_reopen_without_storing_title_or_answer(self):
        self.outcome.return_value = 'unknown-private-answer'
        self.assertEqual(self.report(), ('pending', False))
        self.assert_no_replay()
        for path in self.path.iterdir():
            data = path.read_bytes()
            for marker in (self.account, FIXTURE, 'episode', 'show_trakt_id', self.outcome.return_value):
                self.assertNotIn(marker.encode(), data)

    def test_timeout_survives_restart(self):
        self.outcome.side_effect = TimeoutError
        self.assertEqual(self.report(), ('pending', False))
        self.assert_no_replay()

    def test_correction_during_reservation_prevents_submission_and_retires_unsent_marker(self):
        save = self.checkpoint._save

        def correct(row):
            save(row)
            if len(row) > 1:
                self.unchanged.return_value = False

        with patch.object(self.checkpoint, '_save', correct):
            self.assertEqual(self.report(), ('unverified', False))
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.outcome.assert_not_called()
        self.prompt.assert_not_called()

    def test_correction_inside_outcome_prevents_next_and_blocks_replay(self):
        self.outcome.side_effect = lambda *_: setattr(self.unchanged, 'return_value', False) or 'scrobble'
        self.assertEqual(self.report(), ('pending', False))
        self.unchanged.return_value = True
        self.assert_no_replay()

    def test_account_replacement_even_with_reused_generation_cannot_acknowledge(self):
        self.outcome.side_effect = lambda *_: setattr(self, 'account', 'second') or 'scrobble'
        self.assertEqual(self.report(), ('pending', False))
        self.assertEqual(self.checkpoint.recovery(), 'stale')
        self.account = 'synthetic-viewer'
        self.assert_no_replay()

    def test_confirmed_pause_and_scrobble_clear_only_their_own_marker(self):
        self.outcome.return_value = 'pause'
        self.assertEqual(self.report(), ('resume', False))
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.restart()
        self.outcome.return_value = 'scrobble'
        self.assertEqual(self.report(), ('watched', True))
        self.assertEqual(self.report(), ('duplicate', False))
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.outcome.call_count, 2)
        self.account = 'second'
        result = self.session.choose_next(self.session.current, [source(SECOND, NEXT)], lambda _: 0)
        self.assertEqual(result, PlaybackResult.CANCELLED)
        self.assertNotIn(SECOND, self.player.items)

    def test_inflight_and_unacknowledged_stop_exclude_manual_actions_across_restart(self):
        nested = []

        def lost(*_):
            nested.append(self.undo())
            return 'unknown'

        self.outcome.side_effect = lost
        self.assertEqual(self.report(), ('pending', False))
        self.assertEqual(nested, ['blocked'])
        self.restart()
        self.assertEqual(self.undo(), 'blocked')
        self.assertEqual(self.corrections().check(retry_removal=self.confirm), 'blocked')
        self.account = 'other'
        self.assertEqual(self.undo(), 'stale')
        self.confirm.assert_not_called()
        self.read_history.assert_not_called()
        self.manual.assert_not_called()

    def test_manual_dialog_excludes_a_stop_before_the_correction_has_a_marker(self):
        nested = []

        def decline(_):
            nested.append(self.report())
            return False

        self.confirm.side_effect = decline
        self.assertEqual(self.undo(), 'cancelled')
        self.assertEqual(nested, [('pending', False)])
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.manual.assert_not_called()
        self.outcome.assert_not_called()
        self.prompt.assert_not_called()

    def test_uncertain_correction_blocks_reporting_until_exact_readback(self):
        self.assertEqual(self.undo(), 'pending')
        self.restart()
        self.assertEqual(self.checkpoint.recovery(), 'pending')
        self.assertEqual(self.report(), ('pending', False))
        self.outcome.assert_not_called()
        self.assertEqual(self.corrections().check(), 'unchanged')
        self.assertEqual(self.checkpoint.recovery(), 'pending')
        self.read_history.return_value = replace(self.history, plays=self.history.plays[:1])
        self.assertEqual(self.corrections().check(), 'still_watched')
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.manual.assert_called_once()
        # Resolving the marker cannot replay the blocked observation.
        self.assertEqual(self.report(), ('duplicate', False))
        self.outcome.assert_not_called()
        self.restart()
        self.outcome.return_value = 'pause'
        self.assertEqual(self.report(), ('resume', False))
        self.outcome.assert_called_once()

    def test_new_pending_correction_during_series_read_suppresses_next(self):
        nested = []

        def read(*_):
            nested.append(self.undo())
            return rows()

        self.read.side_effect = read
        self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(nested, ['pending'])
        self.assertEqual(self.checkpoint.recovery(), 'pending')
        self.prompt.assert_not_called()
        self.manual.assert_called_once()

    def test_missing_peer_checkpoint_cannot_be_reinitialized_as_idle(self):
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.corrections()._path.unlink()
        self.assertEqual(self.report(), ('pending', False))
        self.outcome.assert_not_called()
        self.prompt.assert_not_called()

    def test_damaged_reporting_marker_prevents_a_manual_prompt(self):
        self.outcome.side_effect = TimeoutError()
        self.assertEqual(self.report(), ('pending', False))
        self.checkpoint._path.write_text('["v1", "pending"]')
        self.assertEqual(self.undo(), 'unavailable')
        self.confirm.assert_not_called()
        self.manual.assert_not_called()

    def test_uncertain_correction_in_last_owner_probe_blocks_approved_successor(self):
        self.assertEqual(self.report(), ('watched', True))
        nested = []

        def owner():
            if self.read.call_count >= 3 and not self.manual.called:
                nested.append(self.undo())
            return 4

        self.session._owner = owner
        result = self.session.choose_next(self.session.current, [source(SECOND, NEXT)], lambda _: 0)
        self.assertEqual(nested, ['pending'])
        self.assertEqual(self.read.call_count, 3)
        self.assertEqual(result, PlaybackResult.CANCELLED)
        self.assertNotIn(SECOND, self.player.items)
        self.assertEqual(self.checkpoint.recovery(), 'pending')
