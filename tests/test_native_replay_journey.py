"""Replay a synthetic episode twice without resurrecting an old stop."""
import unittest
from unittest.mock import Mock

from test_native_playback import EPISODE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class ReplayJourneyTests(unittest.TestCase):
    def start_episode(self):
        self.assertEqual(self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def stop(self):
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return self.session.current

    def setUp(self):
        self.session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
        self.seeks = []
        self.start_episode()
        self.assertEqual(self.session.callbacks.sample(30, 120)(), EventResult.ACCEPTED)
        self.original = self.stop()
        self.start_episode()
        self.assertTrue(self.session.controls.resume(self.original, lambda _: True, self.seeks.append))
        self.assertEqual(self.seeks, [30])

    def test_stop_without_post_seek_sample_never_falls_back_to_original_stop(self):
        recent = self.stop()
        self.assertIsNone(recent.stopped_bookmark())
        self.start_episode()
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.controls.resume(self.original, prompt, self.seeks.append))
        prompt.assert_not_called()
        self.assertEqual(self.seeks, [30])

    def test_post_seek_sample_advances_next_replay_offer(self):
        self.assertEqual(self.session.callbacks.sample(65, 120)(), EventResult.ACCEPTED)
        recent = self.stop()
        self.start_episode()
        prompt = Mock(return_value=True)
        self.assertTrue(self.session.controls.resume(recent, prompt, self.seeks.append))
        prompt.assert_called_once_with(65)
        self.assertEqual(self.seeks, [30, 65])
