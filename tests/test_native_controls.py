"""Viewer actions remain bound to one recording even during same-file replay."""
import unittest
from unittest.mock import Mock

from test_native_playback import MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class RecordingControlTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.player.getAvailableSubtitleStreams = Mock(return_value=['eng', 'fra'])
        self.player.setSubtitleStream = Mock(return_value=None)
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)

    def start(self):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        return self.session.controls

    def stop_partial(self):
        self.assertEqual(self.session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return self.session.current

    def test_previous_controls_cannot_search_or_change_replay_track(self):
        old = self.start()
        self.stop_partial()
        current = self.start()
        dialog = Mock(return_value='selected')
        picker = Mock(return_value=1)
        self.assertEqual(old.search_subtitles(dialog, requested=True), 'stale')
        self.assertEqual(old.select_subtitle(picker, requested=True), 'stale')
        self.assertEqual(current.search_subtitles(dialog, requested=False), 'ignored')
        dialog.assert_not_called()
        picker.assert_not_called()
        self.assertEqual(current.select_subtitle(picker, requested=True, preferred='fra'), 'selected')
        picker.assert_called_once_with(('1. eng', '2. fra (preferred)'))
        self.player.setSubtitleStream.assert_called_once_with(1)

    def test_terminal_callback_inside_search_cannot_open_new_picker_until_return(self):
        controls = self.start()
        picker, nested = Mock(return_value=0), []

        def dialog():
            nested.append(self.session.callbacks.callback('onPlayBackEnded')())
            nested.append(self.session.choose(MOVIE, [source()], picker))
            return 'selected'

        self.assertEqual(controls.search_subtitles(dialog, requested=True), 'stale')
        self.assertEqual(nested, [EventResult.ACCEPTED, PlaybackResult.ALREADY_ATTEMPTED])
        picker.assert_not_called()
        self.start()
        self.assertEqual(len(self.player.items), 2)

    def test_resume_prompt_cannot_seek_across_replay_or_repeat(self):
        self.start()
        previous = self.stop_partial()
        old = self.start()
        recent = self.stop_partial()
        current = self.start()
        prompt, seeks = Mock(return_value=True), []
        self.assertFalse(old.resume(previous, prompt, seeks.append))
        prompt.assert_not_called()
        self.assertTrue(current.resume(recent, prompt, seeks.append))
        self.assertFalse(self.session.controls.resume(recent, prompt, seeks.append))
        prompt.assert_called_once_with(12)
        self.assertEqual(seeks, [12])
