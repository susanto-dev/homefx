"""Synthetic TV journeys. No Kodi, Trakt client or stored account data."""
from copy import copy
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

    def catalogue(self, *lists, current=None):
        return PlaylistCatalogue('viewer', 1, lists, current or (lambda: self.current))

    def test_refresh_keeps_order_and_hidden_flags_but_only_fresh_metadata(self):
        for key in (1, 2, 4):
            self.rows.pin(key)
        self.rows.move(4, 0)
        self.rows.hide(2)
        revision = self.rows.revision
        fresh = self.catalogue(
            Playlist(2, 'Published', 'viewer', False, (self.show,)),
            Playlist(1, 'Retitled', 'creator', False, (self.show,)),
            Playlist(4, 'My new queue', 'viewer', True, (self.movie,)),
        )
        with self.assertRaises(TypeError):
            copy(self.rows)
        self.rows.refresh(fresh)
        self.assertIsNot(self.rows.revision, revision)
        self.assertEqual([(row.id, row.name, visible) for row, visible in self.rows.settings()],
                         [(4, 'My new queue', True), (1, 'Retitled', True), (2, 'Published', False)])
        self.assertEqual(self.rows.home('movie'), (fresh.get(4),))
        self.assertEqual(self.rows.open_row(1), (self.show,))
        with self.assertRaises(PlaylistError):
            self.rows.open_row(2)
        self.assertEqual(self.rows.playlists('Shared name'), ())

    def test_withdrawal_privacy_and_reassigned_ids_require_a_new_pin(self):
        for key in (1, 2, 4):
            self.rows.pin(key)
        self.rows.refresh(self.catalogue(
            Playlist(1, 'Now private', 'creator', True, (self.movie,)),
            Playlist(2, 'Different owner', 'other', False, (self.show,)),
        ))
        self.assertEqual(self.rows.settings(), ())
        self.assertEqual(self.rows.playlists('Now private'), ())
        for key in (1, 2, 4):
            with self.assertRaises(PlaylistError):
                self.rows.open_row(key)
        restored = self.catalogue(
            Playlist(1, 'Public again', 'creator', False, (self.movie,)),
            Playlist(2, 'Private again', 'viewer', True, (self.show,)),
            Playlist(4, 'Returned', 'viewer', False, (self.movie,)),
        )
        self.rows.refresh(restored)
        self.assertEqual(self.rows.settings(), ())
        self.rows.pin(2)
        self.assertEqual(self.rows.open_row(2), (self.show,))

    def test_withdrawal_during_refresh_cannot_restore_a_pin_from_new_listing(self):
        self.rows.pin(1)

        def withdraw():
            self.source.revoke(1)
            return self.current

        fresh = self.catalogue(Playlist(1, 'Returned', 'creator', False, (self.show,)), current=withdraw)
        self.rows.refresh(fresh)
        self.assertEqual(self.rows.settings(), ())
        self.assertEqual(self.rows.playlists(), (fresh.get(1),))
        with self.assertRaises(PlaylistError):
            self.rows.refresh(self.source)

    def test_different_account_generation_or_failed_probe_retires_old_view(self):
        for scope in (('viewer', 2), ('other', 1), ('viewer', 1)):
            with self.subTest(scope=scope):
                rows = HomeRows(self.source)
                rows.pin(2)
                revision = rows.revision
                replacement = PlaylistCatalogue(*scope, [], lambda: None if scope == self.current else scope)
                with self.assertRaises(PlaylistError):
                    rows.refresh(replacement)
                self.assertIsNot(revision, rows.revision)
                for read in (rows.home, rows.settings, rows.playlists, lambda: rows.open_row(2)):
                    with self.assertRaises(PlaylistError):
                        read()

    def test_old_profile_must_still_be_current_even_if_fresh_probe_succeeds(self):
        self.rows.pin(2)
        self.current = ('other', 1)
        with self.assertRaises(PlaylistError):
            self.rows.refresh(self.catalogue(current=lambda: ('viewer', 1)))
        self.current = ('viewer', 1)
        with self.assertRaises(PlaylistError):
            self.rows.settings()

    def test_intervening_refresh_discards_in_flight_cards(self):
        calls = []

        def change():
            calls.append(True)
            if len(calls) == 2:  # Refresh on the closing probe of the page read.
                self.rows.refresh(self.catalogue(Playlist(1, 'Updated', 'creator', False, (self.movie,))))
            return self.current

        self.rows.pin(1)
        current = self.catalogue(Playlist(1, 'Old', 'creator', False, (self.show,)))
        self.rows.refresh(current)
        current._probe = change
        with self.assertRaises(PlaylistError):
            self.rows.open_row(1)
        self.assertEqual(self.rows.open_row(1), (self.movie,))

    def test_revision_tracks_edits_and_observed_withdrawal(self):
        for edit in (lambda: self.rows.pin(1), lambda: self.rows.pin(2), lambda: self.rows.move(2, 0),
                     lambda: self.rows.hide(2), lambda: self.rows.pin(2), lambda: self.rows.unpin(2)):
            revision = self.rows.revision
            edit()
            self.assertIsNot(revision, self.rows.revision)
        revision = self.rows.revision
        self.rows.pin(1)
        self.rows.move(1, 0)
        self.assertIs(self.rows.revision, revision)
        self.source.revoke(1)
        self.assertEqual(self.rows.home(), ())
        self.assertIsNot(self.rows.revision, revision)
