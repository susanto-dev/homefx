"""Explicit, offline My List filtering before a local Home edit."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


class ListFindTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 1))
        movie = Title('movie', 1, 'Movie')
        show = Title('show', 1, 'Series')
        self.lists = (
            Playlist(1, 'Bay', 'guest', False, (show,)),
            Playlist(2, 'Bay', 'viewer', True, (movie,)),
            Playlist(3, 'Bay', 'artist', False, (movie, show)),
            Playlist(4, 'Bay', 'guest', True, (movie,)),
        )
        self.open_lists(self.lists)

    def open_lists(self, lists):
        self.catalogue = PlaylistCatalogue('viewer', 1, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = ListRemote(self.rows)
        self.remote.press('down')
        self.probe.reset_mock()

    def test_find_last_list_then_explicitly_preview_and_pin(self):
        titles = tuple(Title('movie', i, f'Movie {i}') for i in range(1, 101))
        lists = tuple(Playlist(i, f'List {i}', f'creator{i}', False, titles) for i in range(1, 101))
        for query in (' list 100 ', 'CREATOR100'):
            with self.subTest(query=query):
                self.open_lists(lists)
                with patch.object(self.catalogue, 'find', wraps=self.catalogue.find) as headers, \
                        patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as pages:
                    found = self.remote.find(query)
                    self.assertEqual(found, ListView('list', 301, ('List 100 · creator100 · Public',), 0))
                    headers.assert_called_once_with(query)
                    pages.assert_not_called()
                    self.assertEqual(self.probe.call_count, 2)
                    page = self.remote.press('select').preview
                    self.assertEqual(len(page.cards), 20)
                    pages.assert_called_once_with(100, 'all', page=1)
                    self.assertEqual(self.probe.call_count, 6)
                    self.assertEqual(self.remote.pin(page).state, 'pinned')
                    self.assertEqual(self.probe.call_count, 12)
                    self.assertEqual(self.remote.press('back'), found)
                    self.assertEqual((headers.call_count, pages.call_count, self.probe.call_count), (2, 2, 14))
                self.assertEqual([row.id for row in self.rows.home()], [100])

    def test_name_match_respects_media_visibility_and_access(self):
        for control, creators in ((301, ('guest', 'viewer', 'artist')), (302, ('viewer', 'artist')),
                                  (303, ('guest', 'artist')), (304, ('guest', 'artist')), (305, ('viewer',))):
            found = self.remote.find('Bay')
            self.assertEqual(found.control, control)
            self.assertEqual(tuple(label.split(' · ')[1] for label in found.labels), creators)
            self.assertEqual(self.remote.press('back'), ListView('filter', control))
            self.remote.press('right')
        self.assertEqual(self.remote.find('Movie').state, 'empty')
        self.assertEqual(self.remote.find('guest').labels, ('Bay · guest · Public',))
        self.assertEqual(self.rows.settings(), ())

    def test_replacing_query_resets_focus_and_back_clears_it(self):
        self.remote.press('down')
        self.remote.press('down')
        found = self.remote.find('viewer')
        self.assertEqual(found.focus, 0)
        page = self.remote.press('select').preview
        self.assertEqual(self.remote.find('artist').state, 'invalid')
        self.assertEqual(self.remote.press('back'), found)
        self.assertEqual(self.remote.find('artist').labels, ('Bay · artist · Public',))
        self.assertEqual(self.remote.pin(page).state, 'invalid')
        self.assertEqual(self.remote.press('back'), ListView('filter', 301))
        self.assertEqual(len(self.remote.press('down').labels), 3)
        self.assertEqual(self.rows.settings(), ())

    def test_withdrawal_and_refresh_cannot_redirect_a_match(self):
        self.remote.find('Bay')
        self.remote.press('down')
        self.catalogue.revoke(1)
        self.assertEqual(self.remote.press('left').focus, 0)
        self.catalogue.revoke(2)
        self.assertEqual(self.remote.press('select'), ListView('selection_lost', 301))
        self.remote.find('artist')
        self.rows.refresh(PlaylistCatalogue('viewer', 1, self.lists, self.probe))
        self.assertEqual(self.remote.find('viewer'), ListView('selection_lost', 301))
        self.assertEqual(self.rows.settings(), ())

    def test_profile_switch_during_find_discards_private_matches(self):
        self.probe.side_effect = [('viewer', 1), ('viewer', 2)]
        self.assertEqual(self.remote.find('viewer'), ListView('selection_lost', 301))

    def test_invalid_or_out_of_scope_queries_cannot_open_headers(self):
        for query in ('', ' ', 'a\nb', 'x' * 129, None):
            with self.assertRaises(PlaylistError):
                self.remote.find(query)
        self.remote.press('back')
        self.assertEqual(self.remote.find('viewer').state, 'invalid')
        self.remote.close()
        self.assertEqual(self.remote.find('viewer').state, 'closed')
        search = ListRemote.for_search(self.rows, 'guest', 401)
        self.assertEqual(search.find('viewer').state, 'invalid')
        self.probe.assert_not_called()
        self.assertEqual(search.press('down').labels, ('Bay · guest · Public',))
        self.assertEqual(search.find('viewer').state, 'invalid')
        self.assertEqual(search.pin(search.press('select').preview).state, 'invalid')
