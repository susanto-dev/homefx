"""Synthetic reporting is scoped to one selected title and one recorder."""
from copy import copy
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.session_reporting import SessionReporting


class SessionReportingTests(unittest.TestCase):
    def setUp(self):
        self.generation = 2
        self.file = FIXTURE
        self.session = RecordingSession(RecordingPlayer(), 2, lambda: False, lambda: self.generation,
                                        playing_file=lambda: self.file)
        self.exclusive = Mock(return_value=True)
        self.record = Mock(return_value=True)
        self.reporter = SessionReporting(self.session, self.exclusive, self.record)
        self.choose()

    def choose(self):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.selection = self.session.current

    def deliver(self, name):
        self.assertEqual(self.session.callbacks.callback(name)(), EventResult.ACCEPTED)

    def report(self):
        return self.reporter.report(self.selection)

    def test_terminal_owner_check_cannot_transfer_report_to_replacement_player(self):
        self.deliver('onAVStarted')
        self.assertEqual(self.report(), 'recorded')
        self.deliver('onPlayBackStopped')
        original = self.session._player

        def replace():
            self.session._player = RecordingPlayer()
            return True

        self.exclusive.side_effect = replace
        self.assertEqual(self.report(), 'stale')
        self.session._player = original
        self.exclusive.side_effect = None
        self.assertEqual(self.report(), 'stale')
        self.record.assert_called_once()

    def test_one_observation_per_transition_without_watched_inference(self):
        self.assertEqual(self.report(), 'ignored')
        for name in ('onAVStarted', 'onPlayBackPaused', 'onPlayBackResumed', 'onPlayBackEnded'):
            self.deliver(name)
            self.assertEqual(self.report(), 'recorded')
            self.assertEqual(self.report(), 'duplicate')
            if name == 'onAVStarted':
                self.assertEqual(self.session.callbacks.sample(99, 100)(), EventResult.ACCEPTED)
                self.assertEqual(self.report(), 'duplicate')
        events = [call.args[3] for call in self.record.call_args_list]
        self.assertEqual([e.state for e in events], ['playing', 'paused', 'playing', 'ended'])
        self.assertEqual(events[-1].position, 99)
        self.assertTrue(all(event.watched is None for event in events))
        self.assertEqual(self.record.call_args.args[:3], (MOVIE, 2, 1))

    def test_stop_before_av_start_and_old_attempt_are_ignored(self):
        self.deliver('onPlayBackStopped')
        self.assertEqual(self.report(), 'ignored')
        old = self.selection
        self.choose()
        self.deliver('onAVStarted')
        self.assertEqual(self.reporter.report(old), 'stale')
        self.record.assert_not_called()
        self.assertEqual(self.report(), 'recorded')
        self.file = None  # Stopped recorders no longer expose the selected path.
        self.deliver('onPlayBackStopped')
        self.assertEqual(self.report(), 'recorded')
        self.assertEqual(self.record.call_args.args[2], 2)

    def test_second_owner_copy_and_competing_reporter_are_blocked(self):
        with self.assertRaises(ValueError):
            SessionReporting(self.session, self.exclusive, self.record)
        with self.assertRaises(TypeError):
            copy(self.reporter)
        self.deliver('onAVStarted')
        for status in (False, 1, None):
            self.exclusive.return_value = status
            self.assertEqual(self.report(), 'stale')
        self.record.assert_not_called()

    def test_file_replaced_during_start_probe_blocks_recording(self):
        self.deliver('onAVStarted')
        self.exclusive.side_effect = lambda: setattr(self, 'file', '/homefx-rehearsal/other.mp4') or True
        self.assertEqual(self.report(), 'stale')
        self.record.assert_not_called()

    def test_file_replaced_during_pause_probe_blocks_recording(self):
        self.deliver('onAVStarted')
        self.assertEqual(self.report(), 'recorded')
        self.deliver('onPlayBackPaused')
        self.exclusive.side_effect = lambda: setattr(self, 'file', '/homefx-rehearsal/other.mp4') or True
        self.assertEqual(self.report(), 'stale')
        self.record.assert_called_once()

    def test_account_switch_during_probe_blocks_recording(self):
        self.deliver('onAVStarted')
        self.exclusive.side_effect = lambda: setattr(self, 'generation', 3) or True
        self.assertEqual(self.report(), 'stale')
        self.record.assert_not_called()

    def test_queued_stop_during_probe_supersedes_observation(self):
        self.deliver('onAVStarted')
        self.exclusive.side_effect = lambda: bool(self.session.callbacks.callback('onPlayBackStopped'))
        self.assertEqual(self.report(), 'stale')
        self.record.assert_not_called()

    def test_uncertain_acknowledgement_prevents_any_blind_retry(self):
        self.deliver('onAVStarted')
        self.record.side_effect = TimeoutError
        self.assertEqual(self.report(), 'pending')
        self.deliver('onPlayBackPaused')
        self.assertEqual(self.report(), 'pending')
        self.record.assert_called_once()

    def test_nested_report_and_account_swap_during_ack(self):
        nested = []

        def record(*args):
            nested.append(self.report())
            self.generation += 1
            return True

        self.deliver('onAVStarted')
        self.record.side_effect = record
        self.assertEqual(self.report(), 'pending')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.report(), 'pending')
        self.record.assert_called_once()

    def test_resume_queued_before_pause_report_preserves_recording(self):
        self._resume_during_pause_report(False)

    def test_resume_queued_by_exclusivity_check_preserves_recording(self):
        self._resume_during_pause_report(True)

    def _resume_during_pause_report(self, during_guard):
        self.deliver('onAVStarted')
        self.assertEqual(self.report(), 'recorded')
        self.deliver('onPlayBackPaused')
        queued = []
        def resume():
            queued.append(self.session.callbacks.callback('onPlayBackResumed'))
            self.file = None
            return True
        if during_guard:
            self.exclusive.side_effect = resume
        else:
            resume()
        self.assertEqual(self.report(), 'stale')
        self.record.assert_called_once()
        self.file = FIXTURE
        self.exclusive.side_effect = None
        self.assertEqual(queued[0](), EventResult.ACCEPTED)
        self.assertEqual(self.report(), 'duplicate')
        self.deliver('onPlayBackPaused')
        self.assertEqual(self.report(), 'recorded')
