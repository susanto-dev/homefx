"""One private offline recording sink across simulated process restarts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.reporting_restart import ReportingRestart
from tools.session_reporting import SessionReporting


class ReportingRestartTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.account, self.generation = 'synthetic-viewer', 2
        self.sink = Mock(return_value=True)
        self.start()

    def start(self):
        self.checkpoint = ReportingRestart(self.path, lambda: (self.account, self.generation))
        self.session = RecordingSession(RecordingPlayer(), self.generation, lambda: False,
                                        lambda: self.generation, playing_file=lambda: FIXTURE)
        self.reporter = SessionReporting(self.session, lambda: True, self.sink, restart=self.checkpoint)
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.deliver('onAVStarted')

    def deliver(self, event):
        self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)

    def report(self):
        return self.reporter.report(self.session.current)

    def test_confirmed_transitions_leave_no_replay_work(self):
        self.assertEqual(self.report(), 'recorded')
        self.assertEqual(self.report(), 'duplicate')
        self.deliver('onPlayBackStopped')
        self.assertEqual(self.report(), 'recorded')
        self.start()
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.assertEqual(self.sink.call_count, 2)
        self.assertEqual(self.report(), 'recorded')

    def test_lost_terminal_ack_blocks_new_recorder_even_when_attempt_id_repeats(self):
        self.assertEqual(self.report(), 'recorded')
        self.assertEqual(self.session.callbacks.sample(313, 500)(), EventResult.ACCEPTED)
        self.deliver('onPlayBackEnded')
        self.sink.side_effect = TimeoutError('private-response')
        self.assertEqual(self.report(), 'pending')
        for path in self.path.iterdir():
            data = path.read_bytes()
            for marker in (self.account, 'private-response', 'movie', 'ended', FIXTURE, 'position', 'trakt_id'):
                self.assertNotIn(marker.encode(), data)
        self.start()
        self.assertEqual(self.checkpoint.recovery(), 'pending')
        self.assertEqual(self.report(), 'pending')
        self.assertEqual(self.sink.call_count, 2)

    def test_process_interruption_and_account_replacement_cannot_clear_marker(self):
        self.sink.side_effect = SystemExit
        with self.assertRaises(SystemExit):
            self.report()
        for account, generation in [('second', 2), ('synthetic-viewer', 3)]:
            self.account, self.generation = account, generation
            self.start()
            self.assertEqual(self.checkpoint.recovery(), 'stale')
            self.assertEqual(self.report(), 'pending')
        self.sink.assert_called_once()

    def test_other_reporter_cannot_send_inside_unacknowledged_call(self):
        first = self.reporter
        selection = self.session.current
        states = []

        def overlap(*args):
            self.start()
            states.append(self.checkpoint.recovery())
            states.append(self.report())
            return True

        self.sink.side_effect = overlap
        self.assertEqual(first.report(selection), 'recorded')
        self.assertEqual(states, ['pending', 'pending'])
        self.sink.assert_called_once()

    def test_account_changed_during_ack_preserves_original_pending_marker(self):
        self.sink.side_effect = lambda *_: setattr(self, 'account', 'replacement') or True
        self.assertEqual(self.report(), 'pending')
        self.account = 'synthetic-viewer'
        self.start()
        self.assertEqual(self.checkpoint.recovery(), 'pending')
        self.assertEqual(self.report(), 'pending')
        self.sink.assert_called_once()

    def test_missing_or_corrupt_journal_never_authorizes_a_new_report(self):
        self.sink.return_value = 1
        self.assertEqual(self.report(), 'pending')
        self.checkpoint._path.unlink()
        self.start()
        self.assertEqual(self.report(), 'pending')
        self.checkpoint._save(['v1', 'pending'])
        self.start()
        self.assertEqual(self.checkpoint.recovery(), 'unavailable')
        self.assertEqual(self.report(), 'pending')
        self.sink.assert_called_once()

    def test_queued_stop_during_reservation_cannot_reach_sink(self):
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        save = self.checkpoint._save

        def reserve(row):
            save(row)
            if len(row) > 1:
                self.session.callbacks.callback('onPlayBackStopped')

        with patch.object(self.checkpoint, '_save', reserve):
            self.assertEqual(self.report(), 'stale')
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.sink.assert_not_called()

    def test_resume_queued_while_reserving_pause_clears_only_unsent_report(self):
        self.assertEqual(self.report(), 'recorded')
        self.deliver('onPlayBackPaused')
        save = self.checkpoint._save
        queued = []

        def reserve(row):
            save(row)
            if len(row) > 1:
                queued.append(self.session.callbacks.callback('onPlayBackResumed'))

        with patch.object(self.session.current, '_playing_file', lambda: None if queued else FIXTURE), \
                patch.object(self.checkpoint, '_save', reserve):
            self.assertEqual(self.report(), 'stale')
        self.assertEqual(self.checkpoint.recovery(), 'idle')
        self.sink.assert_called_once()
        self.assertEqual(queued[0](), EventResult.ACCEPTED)
        self.deliver('onPlayBackStopped')
        self.assertEqual(self.report(), 'recorded')
        self.assertEqual(self.sink.call_count, 2)
