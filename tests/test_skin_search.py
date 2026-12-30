"""Search into a containing list, explicitly pin locally and reopen Home."""
from copy import copy
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_search import open_playlist, title_search
from tools.skin_view import _plain, home_window, playlist_view


class SearchTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 3)
        movie = Title('movie', 7, 'Ocean [B]')
        series = Title('show', 7, 'Ocean $INFO')
        self.lists = [
            Playlist(5, 'Weekend [B]', 'viewer', True, (movie, series)),
            Playlist(8, 'Public', 'maker', False, (series,)),
            Playlist(9, 'Hidden', 'maker', True, (movie,)),
        ]
        self.rows = HomeRows(self.catalogue())

    def catalogue(self):
        return PlaylistCatalogue(*self.scope, self.lists, lambda: self.scope)

    def test_find_show_choose_private_list_and_reopen(self):
        with TemporaryDirectory() as profile:
            editor = SavedHome(profile, self.catalogue())
            rows = editor.rows
            result = title_search(rows, 403, 'Ocean')
            self.assertEqual(result.cards, (('show', 7, 'Ocean ＄INFO'),))
            self.assertEqual(result.containing(rows, 'show', 7),
                             ((5, 'Weekend (B)', 'viewer', 'Private'), (8, 'Public', 'maker', 'Public')))
            preview = result.preview(rows, 'show', 7, 5)
            self.assertEqual(preview.cards, result.cards)
            self.assertEqual(rows.settings(), ())
            preview.pin(rows)
            editor.save()
            reopened = SavedHome(profile, self.catalogue())
            self.assertEqual(home_window(reopened.rows, 203).rows[0].cards, result.cards)
            with self.assertRaises(PlaylistError):
                result.containing(reopened.rows, 'show', 7)

    def test_movie_and_show_ids_do_not_share_lists(self):
        result = title_search(self.rows, 103, 'ocean')
        self.assertEqual(len(result.cards), 2)
        for key in (8, 9, True):
            with self.assertRaises(PlaylistError):
                result.preview(self.rows, 'movie', 7, key)
        self.assertEqual(title_search(self.rows, 402, 'ocean').cards, (('movie', 7, 'Ocean (B)'),))
        with self.assertRaises(TypeError):
            copy(result)
        self.assertNotIn('ocean', repr(result))

    def test_stale_my_list_and_search_results_cannot_open_replacements(self):
        view = playlist_view(self.rows, 305)
        result = title_search(self.rows, 401, 'Ocean')
        self.assertEqual(open_playlist(self.rows, view).state, 'ready')
        self.lists[0] = Playlist(5, 'Replacement', 'other', False, self.lists[0].items)
        self.rows.refresh(self.catalogue())
        with self.assertRaises(PlaylistError):
            open_playlist(self.rows, view)
        with self.assertRaises(PlaylistError):
            result.preview(self.rows, 'movie', 7, 5)

    def test_withdrawal_and_profile_change(self):
        catalogue = self.catalogue()
        rows = HomeRows(catalogue)
        result = title_search(rows, 401, 'ocean')
        catalogue.revoke(5)
        self.assertEqual(result.containing(rows, 'show', 7), ((8, 'Public', 'maker', 'Public'),))
        with self.assertRaises(PlaylistError):
            result.containing(rows, 'movie', 7)
        self.scope = ('viewer', 4)
        with self.assertRaises(PlaylistError):
            result.containing(rows, 'show', 7)

    def test_lost_matching_alias_during_preview_retires_the_title_choice(self):
        # The selected public list still contains the show under another
        # name. Only the private list matched the original search.
        self.lists[1] = Playlist(8, 'Public', 'maker', False, (Title('show', 7, 'Sea'),))
        catalogue = self.catalogue()
        rows = HomeRows(catalogue)
        result = title_search(rows, 403, 'Ocean')
        self.assertEqual(result.preview(rows, 'show', 7, 8).cards, (('show', 7, 'Sea'),))
        get = catalogue.get

        def withdraw_during_heading(key):
            catalogue.revoke(5)
            return get(key)

        catalogue.get = withdraw_during_heading
        with self.assertRaisesRegex(PlaylistError, 'selection_lost'):
            result.preview(rows, 'show', 7, 8)
        self.assertEqual(rows.settings(), ())
        self.assertEqual(title_search(rows, 403, 'Sea').cards, (('show', 7, 'Sea'),))

    def test_preview_of_one_shared_title_formats_only_the_chosen_list(self):
        shared = Title('movie', 7, 'Ocean [B]')
        lists = [Playlist(key, f'Row [{key}]', 'maker', False, (shared,)) for key in range(1, 101)]
        current = Mock(return_value=self.scope)
        rows = HomeRows(PlaylistCatalogue(*self.scope, lists, current))
        result = title_search(rows, 402, 'Ocean')
        self.assertEqual(len(result.containing(rows, 'movie', 7)), 100)
        current.reset_mock()
        with patch('tools.skin_search._plain', wraps=_plain) as format_label:
            preview = result.preview(rows, 'movie', 7, 100)
        self.assertEqual(preview.header, 'Row (100) · maker · Public')
        self.assertEqual(preview.cards, result.cards)
        # Recheck the card but leave list labels to the selected preview.
        format_label.assert_called_once_with(shared.title)
        self.assertEqual(current.call_count, 6)

    def test_preview_rechecks_only_after_withdrawal_and_keeps_remaining_match(self):
        catalogue = self.catalogue()
        rows = HomeRows(catalogue)
        result = title_search(rows, 403, 'Ocean')
        catalogue.search_titles = Mock(wraps=catalogue.search_titles)
        expected = result.preview(rows, 'show', 7, 8)
        self.assertEqual(catalogue.search_titles.call_count, 1)
        get = catalogue.get

        def withdraw_other_copy(key):
            catalogue.revoke(5)
            return get(key)

        catalogue.get = withdraw_other_copy
        self.assertEqual(result.preview(rows, 'show', 7, 8), expected)
        self.assertEqual(catalogue.search_titles.call_count, 3)

    def test_search_playlist_name_preserves_media_filter(self):
        view = playlist_view(self.rows, 402, query='weekend')
        self.assertEqual(open_playlist(self.rows, view).cards, (('movie', 7, 'Ocean (B)'),))
        with self.assertRaises(PlaylistError):
            title_search(self.rows, 201, 'ocean')
