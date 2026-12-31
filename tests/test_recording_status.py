"""Offline dispatch diagnostics never release a recorder or advance an observer."""
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE
from test_native_selection import source
from tools.native_adapter import RecordingAdapter
from tools.native_capture import CapturedCallbacks, RecordingStatus
from tools.native_playback import EventResult, PlaybackEvents, PlaybackResult


class RecordingStatusTests(unittest.TestCase):
    def setUp(self):
        self.record = Mock(return_value=None)
        self.file = Mock(return_value=FIXTURE)
        self.generation = Mock(return_value=4)
        self.adapter = RecordingAdapter(4, lambda: False, self.generation, record=self.record,
                                        playing_file=self.file, position=lambda: 5, duration=lambda: 10)

    def choose(self, expected=PlaybackResult.ACCEPTED):
        result = self.adapter.session.choose(MOVIE, [source()], lambda _: 0)
        self.assertEqual(result, expected)
        return (self.record.call_args.args[1],)

    def test_lost_acknowledgement_and_delayed_start_do_not_authorize_replay(self):
        queued = []

        def record(item, origin):
            queued.append(self.adapter.capture('onAVStarted', origins=(origin,)))
            raise TimeoutError('private recording error')

        self.record.side_effect = record
        tags = self.choose(PlaybackResult.START_UNCERTAIN)
        self.generation.reset_mock()
        before = self.adapter.status(origins=tags)
        self.assertEqual(before, RecordingStatus('pending', 'unseen'))
        self.assertEqual(self.adapter.session.callbacks.status(), before)
        self.file.assert_not_called()
        self.generation.assert_not_called()
        self.choose(PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(queued[0](), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.status(origins=tags), RecordingStatus('accepted', 'unseen'))
        self.assertEqual(before.startup, 'pending')
        self.choose(PlaybackResult.ALREADY_ATTEMPTED)
        self.record.assert_called_once()

    def test_same_file_replay_keeps_pending_and_failed_deliveries_separate(self):
        first = self.choose()
        self.assertEqual(self.adapter.capture('onPlayBackStarted', origins=first)(), EventResult.INVALID)
        self.assertEqual(self.adapter.status(origins=first), RecordingStatus('unseen', 'unseen'))
        end = self.adapter.capture('onPlayBackEnded', origins=first)
        self.assertEqual(self.adapter.status(origins=first).terminal, 'pending')
        self.assertEqual(end(), EventResult.INVALID)  # No AV start.
        self.assertEqual(self.adapter.status(origins=first).terminal, 'unconfirmed')
        self.choose(PlaybackResult.ALREADY_ATTEMPTED)
        late = self.adapter.capture('onPlayBackStopped', origins=first)
        error = self.adapter.capture('onPlayBackError', origins=first)
        self.assertEqual(self.adapter.status(origins=first).terminal, 'pending')
        self.assertEqual(error(), EventResult.ACCEPTED)
        second = self.choose()
        for tags in ((), first + second, first + first, (FIXTURE,), list(second)):
            self.assertIsNone(self.adapter.status(origins=tags))
        self.assertEqual(late(), EventResult.STALE)
        self.assertEqual(self.adapter.status(origins=first), RecordingStatus('unseen', 'accepted'))
        self.assertEqual(self.adapter.status(origins=second), RecordingStatus('unseen', 'unseen'))

    def test_account_change_consumes_delayed_events_without_freeing_reservation(self):
        tags = self.choose()
        startup = self.adapter.capture('onAVStarted', origins=tags)
        stop = self.adapter.capture('onPlayBackStopped', origins=tags)
        self.generation.return_value = 5
        self.assertEqual(self.adapter.status(origins=tags), RecordingStatus('pending', 'pending'))
        self.assertEqual(startup(), EventResult.TERMINAL)
        self.assertEqual(stop(), EventResult.TERMINAL)
        self.assertEqual(self.adapter.status(origins=tags), RecordingStatus('unconfirmed', 'unconfirmed'))
        self.choose(PlaybackResult.ALREADY_ATTEMPTED)
        self.record.assert_called_once()

    def test_busy_delivery_consumes_only_one_of_two_pending_notifications(self):
        probe = Mock(return_value=False)
        observer = PlaybackEvents(2, 4, probe, lambda: 4)
        callbacks = CapturedCallbacks.for_dispatch(observer, 2, 4)
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        first = callbacks.callback('onPlayBackStopped')
        second = callbacks.callback('onPlayBackStopped')
        results = []

        def during_snapshot():
            results.append(first())
            return False

        probe.side_effect = during_snapshot
        self.assertEqual(observer.snapshot().state, 'playing')
        probe.side_effect = None
        self.assertEqual(results[0], EventResult.BUSY)
        self.assertEqual(first(), EventResult.STALE)
        self.assertEqual(callbacks.status(), RecordingStatus('accepted', 'pending'))
        self.assertEqual(second(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.status(), RecordingStatus('accepted', 'accepted'))

    def test_startup_timeout_does_not_synthesize_a_terminal_notification(self):
        clock = Mock(return_value=0)
        observer = PlaybackEvents(2, 4, lambda: False, lambda: 4, clock=clock)
        callbacks = CapturedCallbacks.for_dispatch(observer, 2, 4)
        start = callbacks.callback('onAVStarted')
        clock.reset_mock()
        clock.return_value = 30
        self.assertEqual(callbacks.status(), RecordingStatus('pending', 'unseen'))
        clock.assert_not_called()
        self.assertEqual(start(), EventResult.TERMINAL)
        self.assertEqual(observer.snapshot().state, 'expired')
        self.assertEqual(callbacks.status(), RecordingStatus('unconfirmed', 'unseen'))
        self.assertFalse(callbacks.terminal_accepted)
