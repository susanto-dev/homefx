"""Recording notifications keep their dispatch and ordering through delayed delivery."""
import unittest
from unittest.mock import patch

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_capture import CapturedCallbacks
from tools.native_playback import EventResult, LocalSelection, PlaybackResult


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.probe = lambda: False
        self.selection = LocalSelection(RecordingPlayer(), 1, 4, lambda: self.probe(), lambda: 4,
                                        confirmed=MOVIE, candidates=[source()])
        self.capture = CapturedCallbacks(self.selection)

    def dispatch(self):
        self.assertEqual(self.selection.choose(lambda _: 0), PlaybackResult.ACCEPTED)

    def test_pre_dispatch_start_cannot_be_delivered_after_play(self):
        early = self.capture.callback('onAVStarted')
        self.dispatch()
        self.assertEqual(early(), EventResult.STALE)
        self.assertEqual(self.selection.snapshot().state, 'waiting')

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
        delivered = []
        stop = self.capture.callback('onPlayBackStopped')

        def during_snapshot():
            delivered.append(stop())
            return False

        self.probe = during_snapshot
        self.selection.snapshot()
        self.probe = lambda: False
        self.assertEqual(delivered, [EventResult.BUSY])
        self.assertEqual(stop(), EventResult.STALE)
        self.assertEqual(self.selection.snapshot().state, 'playing')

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
