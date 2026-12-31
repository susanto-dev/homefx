"""Focus on a visible synthetic card only while the originating Home view is current."""
from copy import copy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_view import home_window


class DetailsTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        items = tuple(Title(kind, i, f'[B]Private {kind} ${i}') for i in range(1, 15)
                      for kind in ('movie', 'show'))
        self.lists = [Playlist(i, f'List {i}', 'viewer', True, items) for i in range(1, 5)]
        self.catalogue = self.snapshot()
        self.rows = HomeRows(self.catalogue)
        for row in self.lists:
            self.rows.pin(row.id)
        self.window = home_window(self.rows, 201, first=2, count=2)

    def snapshot(self):
        return PlaylistCatalogue('viewer', 1, self.lists, lambda: self.scope)

    def select(self):
        return open_details(self.rows, self.window, 3, 'show', 1)

    def assert_lost(self, details):
        for read in (details.card, details.return_focus):
            with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
                read(self.rows)
        with self.assertRaises(PlaylistError):
            self.select()

    def test_same_numeric_id_and_same_title_in_two_rows_keep_exact_focus(self):
        details = self.select()
        self.assertEqual(details.card(self.rows), ('show', 1, '(B)Private show ＄1'))
        fresh, row, card = details.return_focus(self.rows)
        self.assertIsNot(fresh, self.window)
        self.assertEqual((fresh, row, card), (self.window, 1, 1))
        self.assertEqual(fresh.next_id, 4)
        self.assertNotIn('Private', repr(details))
        with self.assertRaises(TypeError):
            copy(details)

    def test_filter_is_retained_and_offscreen_cards_are_unavailable(self):
        shows = home_window(self.rows, 203, first=3, count=1)
        details = open_details(self.rows, shows, 3, 'show', 14)
        self.assertEqual(details.return_focus(self.rows), (shows, 0, 13))
        for view, row, kind, title in ((shows, 3, 'movie', 1), (self.window, 3, 'show', 14),
                                       (self.window, 4, 'show', 1), (shows, 3, 'show', True),
                                       (shows, 3.0, 'show', 1)):
            with self.assertRaises(PlaylistError):
                open_details(self.rows, view, row, kind, title)

    def test_ambiguous_or_substituted_visible_data_cannot_open_details(self):
        first, row = self.window.rows
        for cards in (row.cards[:3] + row.cards[1:2], (('movie', True, row.cards[0][2]),) + row.cards[1:],
                      row.cards[::-1]):
            forged = replace(self.window, rows=(first, replace(row, cards=cards)))
            with self.assertRaises(PlaylistError):
                open_details(self.rows, forged, 3, 'show', 1)
        with self.assertRaises(PlaylistError):
            open_details(self.rows, replace(self.window, rows=(row, row)), 3, 'show', 1)

    def test_identical_refresh_requires_a_new_selection(self):
        details = self.select()
        self.rows.refresh(self.snapshot())
        self.assert_lost(details)
        self.window = home_window(self.rows, 201, first=2, count=2)
        self.assertEqual(self.select().card(self.rows)[0], 'show')

    def test_hide_then_restore_does_not_revive_access(self):
        details = self.select()
        self.rows.hide(3)
        self.assert_lost(details)
        self.rows.pin(3)
        self.assert_lost(details)

    def test_switch_profile_drops_details_and_back_target(self):
        details = self.select()
        self.scope = ('replacement', 1)
        self.assert_lost(details)

    def test_revoke_during_final_card_read_discards_the_entire_view(self):
        details = self.select()
        original = self.rows.open_row

        def withdraw(key, kind, *, page=1):
            result = original(key, kind, page=page)
            if key == 3:
                self.catalogue.revoke(3)
            return result

        with patch.object(self.rows, 'open_row', side_effect=withdraw):
            self.assert_lost(details)
