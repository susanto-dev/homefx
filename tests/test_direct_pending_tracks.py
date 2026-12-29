"""An in-flight terminal notification vetoes track controls without releasing playback."""
import unittest
from unittest.mock import Mock

from test_direct_playback import LINK, MEDIA, MOVIE
from tools.direct_selection import DirectSelection
from tools.direct_session import DirectRecordingSession
from resources.lib.debrid_client import Download
from resources.lib.playback import PlaybackResult
from resources.lib.playback_events import EventResult


class PendingTrackTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.provider.current_generation.return_value = 7
        self.provider.unrestrict.return_value = Download('fixture', MEDIA, 'demo.mp4', 42)
        self.tracks = Mock()
        self.tracks.getAvailableSubtitleStreams.return_value = ['eng']
        self.tracks.setSubtitleStream.return_value = None
        self.session = DirectRecordingSession(self.provider, Mock(return_value=True), lambda: False,
                                              track_player=self.tracks)
        self.start()

    def play(self):
        choice = DirectSelection(MOVIE, LINK, 7).confirm(title_matches=True, authorized=True, host_supported=True)
        return self.session.play(choice, MOVIE, 7)

    def start(self):
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_pending_stop_blocks_tracks_and_replay_until_delivery(self):
        stop = self.session.callbacks.callback('onPlayBackStopped')
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'stale')
        self.tracks.getAvailableSubtitleStreams.assert_not_called()
        self.assertEqual(self.session.snapshot().state, 'playing')
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.provider.unrestrict.assert_called_once()
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.start()
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'selected')
        self.tracks.setSubtitleStream.assert_called_once_with(0)

    def test_end_captured_in_picker_prevents_setter(self):
        pending = []

        def pick(_):
            pending.append(self.session.callbacks.callback('onPlayBackEnded'))
            return 0

        self.assertEqual(self.session.tracks.select_subtitle(pick, requested=True), 'stale')
        self.tracks.setSubtitleStream.assert_not_called()
        self.assertEqual(pending[0](), EventResult.ACCEPTED)

    def test_reader_replaced_during_picker_requires_a_fresh_request(self):
        replacement = Mock(return_value=['eng'])

        def pick(_):
            self.tracks.getAvailableSubtitleStreams = replacement
            return 0

        controls = self.session.tracks
        self.assertEqual(controls.select_subtitle(pick, requested=True), 'stale')
        replacement.assert_not_called()
        self.tracks.setSubtitleStream.assert_not_called()
        self.assertFalse(controls.busy)
        self.assertEqual(controls.select_subtitle(lambda _: 0, requested=True), 'selected')
        self.tracks.setSubtitleStream.assert_called_once_with(0)
        self.provider.unrestrict.assert_called_once()

    def test_error_captured_inside_setter_leaves_one_uncertain_change(self):
        pending = []

        def change(_):
            pending.append(self.session.callbacks.callback('onPlayBackError'))

        self.tracks.setSubtitleStream.side_effect = change
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'uncertain')
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'stale')
        self.tracks.setSubtitleStream.assert_called_once_with(0)
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
