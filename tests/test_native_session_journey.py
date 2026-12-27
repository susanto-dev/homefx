"""Rehearse delayed notifications across repeated choices of the same movie."""
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_resume import ResumeTransfer
from tools.native_session import RecordingSession


class RecordingJourneyTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.generation = 4
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: self.generation)
        self.picker = Mock(return_value=0)

    def choose(self):
        return self.session.choose(MOVIE, [source()], self.picker)

    def test_lost_acknowledgement_then_stop_and_same_file_resume_with_a_delayed_end(self):
        starts = []

        def lose_response():
            starts.append(self.session.callbacks.callback('onAVStarted')())
            raise TimeoutError()

        self.player.on_play = lose_response
        self.assertEqual(self.choose(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(starts, [EventResult.ACCEPTED])
        first, events = self.session.current, self.session.callbacks
        self.assertEqual(events.sample(12, 120)(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
        self.picker.assert_called_once()
        self.assertEqual(events.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        delayed_end = events.callback('onPlayBackEnded')

        self.player.on_play = None
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        replay = self.session.current
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(delayed_end(), EventResult.TERMINAL)
        self.assertEqual(replay.snapshot().state, 'playing')
        seeks = []
        self.assertTrue(ResumeTransfer(first).offer(replay, lambda _: True, seeks.append))
        self.assertEqual(seeks, [12])
        self.assertEqual(self.player.items, [FIXTURE, FIXTURE])

    def test_owner_loss_before_stop_delivery_cannot_release_the_recorder(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        events = self.session.callbacks
        self.assertEqual(events.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(events.sample(12, 120)(), EventResult.ACCEPTED)
        stop = events.callback('onPlayBackStopped')
        self.generation += 1
        self.assertEqual(stop(), EventResult.TERMINAL)
        self.assertIsNone(self.session.current.stopped_bookmark())
        self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
        self.picker.assert_called_once()
        self.assertEqual(self.player.items, [FIXTURE])
