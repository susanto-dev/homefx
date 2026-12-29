"""Synthetic completion responses across process loss, account switches and corrections."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from test_native_series_offer import rows
from tools.completion_next import review_and_offer
from tools.completion_review import CompletionReview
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
        self.restart()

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
