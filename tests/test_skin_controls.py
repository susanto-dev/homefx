"""Rehearse Home, resume, subtitles and return on a single synthetic attempt."""
from unittest import TestCase
from unittest.mock import Mock

from test_skin_resume import MOVIE, NOW, REMOTE
from test_skin_source import local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import observe_landing, resume_local
from tools.skin_source import SkinSource
from tools.skin_subtitles import search_subtitles
from tools.skin_view import home_window


class ControlsTests(TestCase):
    def setUp(self):
        card = Title('movie', MOVIE['trakt_id'], 'Example')
        listing = Playlist(1, 'Private', 'viewer', True, (card,))
        self.rows = HomeRows(PlaylistCatalogue('viewer', 4, [listing], lambda: ('viewer', 4)))
        self.rows.pin(1)
        self.window = home_window(self.rows, 202)
        self.source = SkinSource(self.rows, lambda: False)
        details = open_details(self.rows, self.window, 1, 'movie', card.id)
        self.assertEqual(self.source.choose(details, MOVIE, requested=True, local=[local(MOVIE)],
                                            picker=lambda *_: 0), 'accepted')
        self.handle = self.source.local_callbacks
        self.dialog = Mock(return_value='selected')
        self.view = ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE)

    def resume(self, prompt):
        return resume_local(self.source, self.handle, started_ns=0, as_of=NOW, read=lambda: self.view,
                            prompt=prompt)

    def subtitles(self):
        return search_subtitles(self.source, self.handle, self.dialog, requested=True).state

    def test_reservation_and_return(self):
        self.assertFalse(self.source.active(self.handle))
        self.handle.callback('onAVStarted')()
        nested = []

        def prompt(*_):
            nested.append(self.subtitles())
            return 0

        self.assertEqual(self.resume(prompt), ('resume', REMOTE.position))
        self.assertEqual(nested, ['busy'])
        self.dialog.assert_not_called()
        self.handle.sample(REMOTE.position, REMOTE.duration)()
        self.assertTrue(observe_landing(self.source, self.handle, 1))
        self.assertEqual(self.subtitles(), 'selected')
        deliver = self.handle.callback('onPlayBackStopped')
        self.assertEqual(self.subtitles(), 'stale')
        self.dialog.assert_called_once_with()
        self.assertIsNone(self.source.take_focus(self.handle))
        deliver()
        self.assertEqual(self.source.take_focus(self.handle), (self.window, 0, 0))

    def test_manual_subtitles_end_the_startup_prompt(self):
        self.handle.callback('onAVStarted')()
        prompt = Mock(return_value=0)
        self.assertEqual(self.subtitles(), 'selected')
        self.assertIsNone(self.resume(prompt)[1])
        prompt.assert_not_called()
