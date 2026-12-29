"""Kodi callback names and tagged readings against a real offline observer."""
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from tools.native_callbacks import NativeCallbacks
from tools.native_playback import EventResult, LocalSelection, NativePlayback, PlaybackResult


def tags(sequence):
    return dict(attempt_id=8, generation=4, sequence=sequence)


class NativeCallbackTests(unittest.TestCase):
    def setUp(self):
        self.generation = 4
        self.probe = lambda: False
        self.playback = NativePlayback(RecordingPlayer(), 8, 4, lambda: self.probe(), lambda: self.generation,
                                       confirmed=MOVIE, fixture=FIXTURE, clock=lambda: 100)
        self.bridge = NativeCallbacks(self.playback)
        self.assertEqual(self.playback.dispatch(MOVIE), PlaybackResult.ACCEPTED)

    def test_only_correlated_av_start_can_leave_waiting(self):
        for name in ('onPlayBackStarted', 'onAVChange', 'av_started', []):
            with self.subTest(name=name):
                self.assertEqual(self.bridge.callback(name, **tags(1)), EventResult.INVALID)
        for key in tags(1):
            with self.subTest(missing=key):
                partial = tags(1)
                del partial[key]
                self.assertEqual(self.bridge.callback('onAVStarted', **partial), EventResult.INVALID)
                self.assertEqual(self.bridge.sample(20, 60, **partial), EventResult.INVALID)
        self.assertEqual(self.playback.snapshot().state, 'waiting')
        self.assertEqual(self.bridge.callback('onAVStarted', **tags(1)), EventResult.ACCEPTED)

    def test_delayed_sample_and_stop_cannot_overwrite_newer_pause_or_seek(self):
        send = self.bridge.callback
        self.assertEqual(send('onAVStarted', **tags(1)), EventResult.ACCEPTED)
        self.assertEqual(self.bridge.sample(45, 90, **tags(2)), EventResult.ACCEPTED)
        self.assertEqual(send('onPlayBackPaused', **tags(4)), EventResult.ACCEPTED)
        self.assertEqual(self.bridge.sample(48, 90, **tags(3)), EventResult.STALE)
        self.assertEqual(self.playback.snapshot().progress, 50)
        self.assertEqual(self.bridge.sample(12, **tags(5)), EventResult.ACCEPTED)
        self.assertEqual(send('onPlayBackStopped', **tags(4)), EventResult.STALE)
        self.assertEqual(send('onPlayBackResumed', **tags(6)), EventResult.ACCEPTED)
        self.assertEqual(send('onPlayBackEnded', **tags(7)), EventResult.ACCEPTED)
        observed = self.playback.snapshot()
        self.assertEqual((observed.state, observed.position, observed.progress, observed.watched),
                         ('ended', 12, None, None))

    def test_old_media_cannot_terminate_the_current_attempt(self):
        send = self.bridge.callback
        for key in ('attempt_id', 'generation'):
            previous = tags(9)
            previous[key] -= 1
            self.assertEqual(send('onPlayBackError', **previous), EventResult.STALE)
        self.assertEqual(send('onPlayBackStopped', **tags(1)), EventResult.ACCEPTED)
        self.assertEqual(send('onAVStarted', **tags(2)), EventResult.TERMINAL)
        self.assertEqual(self.playback.snapshot().state, 'stopped')

    def test_reentrant_sample_returns_busy_without_replay(self):
        self.assertEqual(self.bridge.callback('onAVStarted', **tags(1)), EventResult.ACCEPTED)
        nested = []

        def during_pause():
            self.probe = lambda: False
            nested.append(self.bridge.sample(10, 20, **tags(3)))
            return False

        self.probe = during_pause
        self.assertEqual(self.bridge.callback('onPlayBackPaused', **tags(2)), EventResult.ACCEPTED)
        self.assertEqual(nested, [EventResult.BUSY])
        self.assertIsNone(self.playback.snapshot().position)
        self.assertEqual(self.bridge.callback('onPlayBackError', **tags(4)), EventResult.ACCEPTED)
        self.assertEqual(self.playback.snapshot().state, 'error')

    def test_old_account_sample_is_cleared_before_end(self):
        self.assertEqual(self.bridge.callback('onAVStarted', **tags(1)), EventResult.ACCEPTED)
        self.assertEqual(self.bridge.sample(90, 90, **tags(2)), EventResult.ACCEPTED)
        self.generation += 1
        self.assertEqual(self.bridge.callback('onPlayBackEnded', **tags(3)), EventResult.TERMINAL)
        observed = self.playback.snapshot()
        self.assertEqual((observed.state, observed.position, observed.watched), ('session_changed', None, None))

    def test_invalid_sample_never_probes_or_retires_the_selected_file(self):
        file = Mock(return_value=FIXTURE)
        selection = LocalSelection(RecordingPlayer(), 8, 4, lambda: False, lambda: 4,
                                   confirmed=MOVIE, playing_file=file,
                                   candidates=[dict(identity=MOVIE, fixture=FIXTURE, authorized=True)])
        self.assertEqual(selection.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        bridge = NativeCallbacks(selection)
        self.assertEqual(bridge.callback('onAVStarted', **tags(1)), EventResult.ACCEPTED)
        file.reset_mock()
        file.return_value = None
        self.assertEqual(bridge.sample(80, 60, **tags(2)), EventResult.INVALID)
        file.assert_not_called()
        file.return_value = FIXTURE
        self.assertEqual(bridge.sample(30, 60, **tags(2)), EventResult.ACCEPTED)
        self.assertEqual(selection.snapshot().progress, 50)
