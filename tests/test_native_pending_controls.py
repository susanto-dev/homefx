"""A captured notification can veto a control before the observer receives it."""
import unittest
from unittest.mock import Mock

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class PendingControlTests(unittest.TestCase):
    def start(self, session):
        self.assertEqual(session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_stop_during_picker_blocks_setter_but_only_delivery_releases_recorder(self):
        player = RecordingPlayer()
        player.getAvailableSubtitleStreams = Mock(return_value=['eng'])
        player.setSubtitleStream = Mock(return_value=None)
        session = RecordingSession(player, 4, lambda: False, lambda: 4)
        self.start(session)
        pending = []

        def pick(_):
            pending.append(session.callbacks.callback('onPlayBackStopped'))
            return 0

        self.assertEqual(session.controls.select_subtitle(pick, requested=True), 'stale')
        player.setSubtitleStream.assert_not_called()
        self.assertEqual(session.current.snapshot().state, 'playing')
        picker = Mock(return_value=0)
        self.assertEqual(session.choose(EPISODE, [source(identity=EPISODE)], picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
        self.start(session)
        self.assertEqual(session.controls.select_subtitle(picker, requested=True), 'selected')
        player.setSubtitleStream.assert_called_once_with(0)

    def test_pending_end_blocks_search_and_only_accepted_end_permits_next(self):
        session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
        self.start(session)
        previous = session.current
        end = session.callbacks.callback('onPlayBackEnded')
        dialog = Mock(return_value='selected')
        self.assertEqual(session.controls.search_subtitles(dialog, requested=True), 'stale')
        dialog.assert_not_called()
        prompt = Mock(return_value=True)
        self.assertFalse(session.offer_next(previous, evidence(), prompt, evidence))
        prompt.assert_not_called()
        self.assertEqual(end(), EventResult.ACCEPTED)
        self.assertTrue(session.offer_next(previous, evidence(), prompt, evidence))
        prompt.assert_called_once_with(NEXT)

    def test_late_error_still_vetoes_search_without_manufacturing_a_stop(self):
        session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
        self.start(session)
        error = session.callbacks.callback('onPlayBackError')
        self.assertEqual(session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
        self.assertEqual(error(), EventResult.STALE)
        self.assertEqual(session.current.snapshot().state, 'playing')
        dialog = Mock(return_value='selected')
        self.assertEqual(session.controls.search_subtitles(dialog, requested=True), 'stale')
        dialog.assert_not_called()

    def test_notification_captured_during_resume_confirmation_vetoes_seek(self):
        for event in ('sample', 'onPlayBackPaused', 'onPlayBackStopped'):
            with self.subTest(event=event):
                session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
                self.start(session)
                self.assertEqual(session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
                self.assertEqual(session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
                previous = session.current
                self.start(session)
                pending, seeks = [], []

                def confirm(_):
                    callbacks = session.callbacks
                    pending.append(callbacks.sample(30, 60) if event == 'sample' else callbacks.callback(event))
                    return True

                self.assertFalse(session.controls.resume(previous, confirm, seeks.append))
                self.assertEqual(seeks, [])
                self.assertEqual(pending[0](), EventResult.ACCEPTED)
