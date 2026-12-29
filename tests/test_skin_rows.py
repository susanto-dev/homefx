"""Synthetic TV journeys. No Kodi, Trakt client or stored account data."""
import unittest

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


class HomeRowsTests(unittest.TestCase):
    def setUp(self):
        self.current = ('viewer', 1)
        self.movie = Title('movie', 1, 'Paper Aurora')
        self.show = Title('show', 1, 'Harbor Lights West')
        self.source = PlaylistCatalogue('viewer', 1, [
            Playlist(1, 'Shared name', 'creator', False, (self.show, self.movie)),
            Playlist(2, 'Shared name', 'viewer', True, (self.movie,)),
            Playlist(3, 'Hidden', 'other', True, (self.show,)),
            Playlist(4, 'Draft', 'viewer', False, ()),
        ], lambda: self.current)
        self.rows = HomeRows(self.source)

    def test_find_public_preview_and_pin_alongside_private(self):
        public, = self.rows.playlists('CREATOR', visibility='public')
        private, = self.rows.playlists(visibility='private')
        self.assertEqual(self.source.preview(public.id), (self.show, self.movie))
        self.assertEqual(self.rows.home(), ())
        for key in (private.id, public.id, private.id, 4):
            self.rows.pin(key)
        self.assertEqual(self.rows.home(), (private, public))
        self.assertEqual(self.rows.home('show'), (public,))
        self.assertEqual(self.rows.open_row(1, 'movie'), (self.movie,))
        self.assertEqual(self.rows.open_row(1, 'show'), (self.show,))
        self.assertEqual(len(self.rows.settings()), 3)

    def test_hide_move_restore_and_unpin_leave_source_untouched(self):
        before = self.rows.playlists()
        self.rows.pin(1)
        self.rows.pin(2)
        self.rows.hide(2)
        self.rows.move(2, 0)
        self.assertEqual(self.rows.settings()[0], (before[1], False))
        with self.assertRaises(PlaylistError):
            self.rows.open_row(2)
        self.rows.pin(2)
        self.assertEqual(self.rows.home('movie'), (before[1], before[0]))
        self.rows.unpin(1)
        self.assertEqual(self.rows.home(), (before[1],))
        self.assertEqual(self.rows.playlists(), before)
        self.assertEqual(HomeRows(self.source).settings(), ())

    def test_revoked_or_foreign_private_list_cannot_be_opened_from_old_focus(self):
        self.rows.pin(1)
        self.source.revoke(1)
        for key in (1, 3, True):
            with self.assertRaises(PlaylistError):
                self.rows.pin(key)
            with self.assertRaises(PlaylistError):
                self.rows.open_row(key)
        self.assertEqual(self.rows.settings(), ())

    def test_account_replacement_expires_public_and_private_rows_even_on_return(self):
        self.rows.pin(1)
        self.rows.pin(2)
        for self.current in [('viewer', 2), ('viewer', 1)]:
            for action in (self.rows.settings, self.rows.home, lambda: self.rows.open_row(2)):
                with self.assertRaises(PlaylistError):
                    action()

    def test_invalid_moves_do_not_change_order(self):
        self.rows.pin(1)
        self.rows.pin(2)
        before = self.rows.settings()
        for index in (-1, True, 2):
            with self.assertRaises(PlaylistError):
                self.rows.move(2, index)
        self.assertEqual(self.rows.settings(), before)
