"""Restore Home only on delivery of the correlated terminal callback."""
from unittest import TestCase

from test_skin_source import MOVIE, local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_source import SkinSource
from tools.skin_view import home_window


class ReturnTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        cards = (Title('show', 8, 'Series'), Title('movie', 1, 'First'), Title('movie', 8, 'Second'))
        self.catalogue = PlaylistCatalogue('viewer', 4, [Playlist(5, 'Films', 'viewer', True, cards)],
                                           lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        self.source = SkinSource(self.rows, lambda: False)
        self.window = home_window(self.rows, 202)

    def start(self):
        selected = open_details(self.rows, self.window, 5, 'movie', 8)
        self.assertEqual(self.source.choose(selected, MOVIE.copy(), requested=True,
                                            local=[local(MOVIE)], picker=lambda *_: 0), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        return handle

    def test_delayed_stop_and_exactly_one_filtered_return(self):
        handle = self.start()
        deliver = handle.callback('onPlayBackStopped')
        self.assertIsNone(self.source.take_focus(handle))
        deliver()
        self.assertEqual(self.source.take_focus(handle), (self.window, 0, 1))
        self.assertIsNone(self.source.take_focus(handle))

    def test_older_handle_cannot_consume_the_next_return(self):
        old = self.start()
        old.callback('onPlayBackStopped')()
        new = self.start()
        new.callback('onPlayBackEnded')()
        self.assertIsNone(self.source.take_focus(old))
        self.assertEqual(self.source.take_focus(new), (self.window, 0, 1))

    def test_access_loss_retires_the_return(self):
        handle = self.start()
        handle.callback('onPlayBackStopped')()
        self.scope = ('viewer', 5)
        self.assertIsNone(self.source.take_focus(handle))
        self.scope = ('viewer', 4)
        self.assertIsNone(self.source.take_focus(handle))

    def test_unpinned_row_cannot_be_restored(self):
        handle = self.start()
        handle.callback('onPlayBackStopped')()
        self.rows.hide(5)
        self.assertIsNone(self.source.take_focus(handle))
