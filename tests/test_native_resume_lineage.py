"""Only the last dispatch in this recording session can supply a resume."""
import unittest
from unittest.mock import Mock

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class ResumeLineageTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        self.prompt = Mock(return_value=True)
        self.seeks = []

    def start(self, session):
        self.assertEqual(session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def stop_at(self, session, position):
        self.start(session)
        self.assertEqual(session.callbacks.sample(position, 60)(), EventResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return session.current

    def assert_stale(self, previous):
        self.start(self.session)
        self.assertFalse(self.session.controls.resume(previous, self.prompt, self.seeks.append))
        self.prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_newer_stop_supersedes_older_position(self):
        old = self.stop_at(self.session, 12)
        self.stop_at(self.session, 34)
        self.assert_stale(old)

    def test_completion_supersedes_older_position(self):
        old = self.stop_at(self.session, 12)
        self.start(self.session)
        self.assertEqual(self.session.callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        self.assert_stale(old)

    def test_other_sessions_first_stop_cannot_replace_this_sessions_first_stop(self):
        other = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        foreign = self.stop_at(other, 12)
        self.stop_at(self.session, 34)
        self.assert_stale(foreign)

    def test_cancelled_picker_preserves_latest_stop(self):
        self.stop_at(self.session, 12)
        latest = self.stop_at(self.session, 34)
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: -1), PlaybackResult.CANCELLED)
        self.start(self.session)
        self.assertTrue(self.session.controls.resume(latest, self.prompt, self.seeks.append))
        self.prompt.assert_called_once_with(34)
        self.assertEqual(self.seeks, [34])
