"""Recording notifications keep their dispatch and ordering through delayed delivery."""
import copy
import pickle
import unittest
from unittest.mock import patch

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_capture import CapturedCallbacks
from tools.native_playback import EventResult, LocalSelection, PlaybackEvents, PlaybackResult


class DispatchCaptureTests(unittest.TestCase):
    def test_rejected_unused_handle_cannot_capture_late_events(self):
        observer = PlaybackEvents(2, 4, lambda: False, lambda: 4)
        capture = CapturedCallbacks.for_dispatch(observer, 2, 4)
        self.assertEqual(capture.callback('unknown')(), EventResult.INVALID)
        with self.assertRaisesRegex(TypeError, '^noncopyable_capture$'):
            copy.copy(capture)
        self.assertTrue(capture.close_if_unused())
        self.assertEqual(capture.callback('onAVStarted')(), EventResult.STALE)
        self.assertEqual(capture.sample(5, 10)(), EventResult.STALE)
        with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
            CapturedCallbacks.for_dispatch(observer, 2, 4)
        self.assertEqual(observer.snapshot().state, 'waiting')

    def test_pending_start_blocks_retirement_before_delivery(self):
        observer = PlaybackEvents(2, 4, lambda: False, lambda: 4)
        capture = CapturedCallbacks.for_dispatch(observer, 2, 4)
        start = capture.callback('onAVStarted')
        self.assertFalse(capture.close_if_unused())
        with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
            CapturedCallbacks.for_dispatch(observer, 2, 4)
        self.assertEqual(start(), EventResult.ACCEPTED)
        self.assertFalse(capture.close_if_unused())
        stop = capture.callback('onPlayBackStopped')
        self.assertTrue(capture.terminal_captured)
        self.assertFalse(capture.terminal_accepted)
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertTrue(capture.terminal_accepted)

    def test_binding_during_an_observer_probe_fails_without_spending_the_claim(self):
        def cancelled():
            with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
                CapturedCallbacks.for_dispatch(observer, 2, 4)
            return False

        observer = PlaybackEvents(2, 4, cancelled, lambda: 4)
        self.assertEqual(observer.snapshot().state, 'waiting')
        capture = CapturedCallbacks.for_dispatch(observer, 2, 4)
        self.assertEqual(capture.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_direct_capture_requires_matching_tags_and_a_fresh_observer(self):
        observer = PlaybackEvents(1, 0, lambda: False, lambda: 0)
        for target, attempt, generation in ((None, 1, 0), (observer, 2, 0), (observer, 1, 1),
                                            (observer, True, 0), (observer, 1, False)):
            with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
                CapturedCallbacks.for_dispatch(target, attempt, generation)
        capture = CapturedCallbacks.for_dispatch(observer, 1, 0)
        self.assertEqual(capture.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_already_started_observer_cannot_switch_to_a_new_capture_counter(self):
        observer = PlaybackEvents(1, 0, lambda: False, lambda: 0)
        self.assertEqual(observer.observe(1, 0, 1, 'av_started'), EventResult.ACCEPTED)
        with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
            CapturedCallbacks.for_dispatch(observer, 1, 0)

    def test_direct_samples_and_callbacks_share_one_delivery_order(self):
        observer = PlaybackEvents(2, 4, lambda: False, lambda: 4)
        capture = CapturedCallbacks.for_dispatch(observer, 2, 4)
        self.assertEqual(capture.callback('onAVStarted')(), EventResult.ACCEPTED)
        delayed = capture.callback('onPlayBackStopped')
        sample = capture.sample(35, 60)
        self.assertEqual(sample(), EventResult.ACCEPTED)
        self.assertEqual(sample(), EventResult.STALE)
        self.assertEqual(delayed(), EventResult.STALE)
        self.assertFalse(capture.terminal_accepted)
        snapshot = observer.snapshot()
        self.assertEqual((snapshot.state, snapshot.position), ('playing', 35))


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.probe = lambda: False
        self.selection = LocalSelection(RecordingPlayer(), 1, 4, lambda: self.probe(), lambda: 4,
                                        confirmed=MOVIE, candidates=[source()])
        self.capture = CapturedCallbacks(self.selection)

    def dispatch(self):
        self.assertEqual(self.selection.choose(lambda _: 0), PlaybackResult.ACCEPTED)

    def test_another_handle_cannot_restart_the_sequence_before_a_stop(self):
        self.dispatch()
        self.assertEqual(self.capture.callback('onAVStarted')(), EventResult.ACCEPTED)
        with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
            CapturedCallbacks(self.selection)
        self.assertEqual(self.capture.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.selection.snapshot().state, 'stopped')

    def test_copy_cannot_fork_sample_and_stop_sequences(self):
        self.dispatch()
        self.assertEqual(self.capture.callback('onAVStarted')(), EventResult.ACCEPTED)
        for duplicate in (copy.copy, copy.deepcopy, pickle.dumps):
            with self.subTest(operation=duplicate.__name__):
                with self.assertRaisesRegex(TypeError, '^noncopyable_capture$'):
                    duplicate(self.capture)
        self.assertEqual(self.capture.sample(23, 90)(), EventResult.ACCEPTED)
        self.assertEqual(self.capture.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.selection.stopped_bookmark()['position'], 23)

    def test_pre_dispatch_start_cannot_be_delivered_after_play(self):
        early = self.capture.callback('onAVStarted')
        self.dispatch()
        self.assertEqual(early(), EventResult.STALE)
        self.assertEqual(self.selection.snapshot().state, 'waiting')

    def test_started_selection_cannot_restart_sequence_with_a_late_capture_handle(self):
        selected = LocalSelection(RecordingPlayer(), 1, 4, lambda: False, lambda: 4,
                                  confirmed=MOVIE, candidates=[source()])
        self.assertEqual(selected.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(selected.observe(1, 4, 1, 'av_started'), EventResult.ACCEPTED)
        with self.assertRaisesRegex(ValueError, '^invalid_capture_target$'):
            CapturedCallbacks(selected)
        self.assertEqual(selected.observe(1, 4, 2, 'stopped'), EventResult.ACCEPTED)

    def test_delayed_sample_and_end_cannot_overtake_newer_reading(self):
        self.dispatch()
        self.assertEqual(self.capture.callback('onAVStarted')(), EventResult.ACCEPTED)
        old = self.capture.sample(20, 80)
        end = self.capture.callback('onPlayBackEnded')
        self.assertEqual(self.capture.sample(4, 80)(), EventResult.ACCEPTED)
        self.assertEqual(end(), EventResult.STALE)
        self.assertEqual(old(), EventResult.STALE)
        snapshot = self.selection.snapshot()
        self.assertEqual((snapshot.state, snapshot.position), ('playing', 4))

    def test_busy_delivery_cannot_be_retried(self):
        self.dispatch()
        self.assertEqual(self.capture.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.capture.sample(4, 80)(), EventResult.ACCEPTED)
        before = self.selection.snapshot()
        delivered = []
        stop = self.capture.callback('onPlayBackStopped')

        def during_snapshot():
            delivered.append(stop())
            return False

        self.probe = during_snapshot
        self.assertEqual(self.selection.snapshot(), before)
        self.probe = lambda: False
        # Both cancellation probes see the same one-shot stop.
        self.assertEqual(delivered, [EventResult.BUSY, EventResult.STALE])
        self.assertEqual(stop(), EventResult.STALE)
        self.assertFalse(self.capture.terminal_accepted)
        self.assertEqual(self.selection.snapshot(), before)

    def test_old_handle_stays_bound_after_another_selection_starts(self):
        self.dispatch()
        old = self.capture
        self.assertEqual(old.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        other = LocalSelection(RecordingPlayer(), 2, 4, lambda: False, lambda: 4,
                               confirmed=MOVIE, candidates=[source()])
        self.assertEqual(other.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(old.callback('onAVStarted')(), EventResult.TERMINAL)
        self.assertEqual(other.snapshot().state, 'waiting')

    @patch('tools.native_capture.MAX_ID', 1)
    def test_malformed_events_and_counter_exhaustion_fail_closed(self):
        self.dispatch()
        self.assertEqual(self.capture.callback([])(), EventResult.INVALID)
        self.assertEqual(self.capture.sample(True, 50)(), EventResult.INVALID)
        self.assertEqual(self.capture.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.capture.sample(7)(), EventResult.INVALID)
        self.assertEqual(self.capture.callback('onPlayBackEnded')(), EventResult.INVALID)
        self.assertEqual(self.selection.snapshot().state, 'playing')
