"""Exercise dispatch provenance separately from matching files and account IDs."""
import unittest
from copy import copy
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE
from test_native_selection import SECOND, source

from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult


class AdapterJourneyTests(unittest.TestCase):
    def setUp(self):
        self.generation = 4
        self.record = Mock(return_value=None)
        self.file = Mock(return_value=FIXTURE)
        self.position = Mock(return_value=21)
        self.duration = Mock(return_value=100)
        self.adapter = self.recorder()

    def recorder(self):
        return RecordingAdapter(4, lambda: False, lambda: self.generation, record=self.record,
                                playing_file=self.file, position=self.position, duration=self.duration)

    def choose(self, adapter):
        self.assertEqual(adapter.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        item, origin = self.record.call_args.args
        self.assertEqual(item, FIXTURE)
        return origin

    def test_picker_cannot_redirect_recording_or_origin(self):
        replacement = Mock(return_value=None)

        def picker(_):
            self.adapter._record = replacement
            self.adapter._dispatch = replacement
            return 0

        self.assertEqual(self.adapter.session.choose(MOVIE, [source()], picker), PlaybackResult.ACCEPTED)
        replacement.assert_not_called()
        self.record.assert_called_once()
        self.assertEqual(self.record.call_args.args[0], FIXTURE)

    def test_nonvoid_response_leaves_start_uncertain(self):
        for reply in (False, True, 1, 'rejected'):
            with self.subTest(reply=reply):
                adapter = self.recorder()
                self.record.return_value = reply
                result = adapter.session.choose(MOVIE, [source()], lambda _: 0)
                self.assertEqual(result, PlaybackResult.START_UNCERTAIN)

    def test_only_one_original_dispatch_can_start_or_sample(self):
        origin = self.choose(self.adapter)
        other = self.choose(self.recorder())  # Same fixture, generation and attempt number.
        callbacks = self.adapter.session.callbacks
        for tags in ((), None, (origin, origin), (origin, other), (other,), (copy(origin),),
                     (FIXTURE,), (1,), (callbacks,), [origin]):
            with self.subTest(tags=tags):
                self.assertEqual(self.adapter.capture('onAVStarted', origins=tags)(), EventResult.INVALID)
                self.assertEqual(self.adapter.sample(origins=tags), EventResult.INVALID)
        self.assertEqual(self.adapter.capture('onPlayBackStarted', origins=(origin,))(), EventResult.INVALID)
        self.assertEqual(callbacks.sequence, 0)
        self.file.assert_not_called()
        self.position.assert_not_called()
        self.duration.assert_not_called()
        self.assertEqual(self.adapter.capture('onAVStarted', origins=(origin,))(), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.capture('onPlayBackStopped')(), EventResult.INVALID)
        self.assertFalse(callbacks.terminal_captured)
        self.assertEqual(self.adapter.sample(origins=(origin,)), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.session.current.snapshot().progress, 21)

    def test_same_file_replay_rejects_ambiguous_stop_and_keeps_old_events_with_first_dispatch(self):
        started = []

        def lost_ack(item, origin):
            started.append(self.adapter.capture('onAVStarted', origins=(origin,))())
            raise TimeoutError

        self.record.side_effect = lost_ack
        session = self.adapter.session
        self.assertEqual(session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(started, [EventResult.ACCEPTED])
        first = self.record.call_args.args[1]
        stop = self.adapter.capture('onPlayBackStopped', origins=(first,))
        delayed = self.adapter.capture('onPlayBackEnded', origins=(first,))
        self.assertEqual(session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.record.side_effect = None
        replay = self.choose(self.adapter)
        self.assertIsNot(first, replay)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=(replay,))(), EventResult.ACCEPTED)
        self.file.reset_mock()
        self.assertEqual(delayed(), EventResult.TERMINAL)
        self.assertEqual(delayed(), EventResult.STALE)
        self.assertEqual(self.adapter.capture('onPlayBackError', origins=(first,))(), EventResult.TERMINAL)
        self.assertEqual(self.adapter.sample(origins=(first,)), EventResult.STALE)
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=(first, replay))(), EventResult.INVALID)
        self.file.assert_not_called()
        self.position.assert_not_called()
        self.assertEqual(session.callbacks.sequence, 1)
        self.assertEqual(session.current.snapshot().state, 'playing')
        self.assertEqual(self.adapter.sample(origins=(replay,)), EventResult.ACCEPTED)

    def test_pause_captured_during_read_discards_pair_and_account_change_blocks_queued_resume(self):
        tags = (self.choose(self.adapter),)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=tags)(), EventResult.ACCEPTED)
        pending = []

        def pause():
            pending.append(self.adapter.capture('onPlayBackPaused', origins=tags))
            return 15

        self.position.side_effect = pause
        self.assertEqual(self.adapter.sample(origins=tags), EventResult.STALE)
        self.duration.assert_not_called()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.assertIsNone(self.adapter.session.current.snapshot().position)
        resume = self.adapter.capture('onPlayBackResumed', origins=tags)
        self.generation += 1
        self.assertEqual(resume(), EventResult.TERMINAL)
        self.assertEqual(self.adapter.session.current.snapshot().state, 'session_changed')

    def test_borrowing_play_method_does_not_issue_another_origin_for_the_same_file(self):
        first = self.choose(self.adapter)
        other = self.recorder()
        other._player.play = self.adapter._player.play
        self.assertEqual(other.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.START_UNCERTAIN)
        self.record.assert_called_once_with(FIXTURE, first)
        self.assertEqual(other.capture('onAVStarted', origins=(first,))(), EventResult.INVALID)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=(first,))(), EventResult.ACCEPTED)

    def test_picker_cancel_issues_no_origin_and_wrong_file_vetoes_tagged_start(self):
        session = self.adapter.session
        self.assertEqual(session.choose(MOVIE, [source()], lambda _: -1), PlaybackResult.CANCELLED)
        self.record.assert_not_called()
        origin = self.choose(self.adapter)
        self.file.return_value = SECOND
        self.assertEqual(self.adapter.capture('onAVStarted', origins=(origin,))(), EventResult.STALE)
        self.file.return_value = FIXTURE
        self.assertEqual(self.adapter.sample(origins=(origin,)), EventResult.STALE)
        self.position.assert_not_called()
