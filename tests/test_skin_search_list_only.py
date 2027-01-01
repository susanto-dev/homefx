"""Return to an exact matching list even when no local title matches the query."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class ListOnlySearchTests(TestCase):
    def setUp(self):
        scope = 'viewer', 4
        self.profile = Mock(return_value=scope)
        lists = [Playlist(i, f'Queue {i}', 'viewer', True, (Title('movie', i, f'Film {i}'),))
                 for i in range(1, 101)]
        self.catalogue = PlaylistCatalogue(*scope, lists, self.profile)
        self.remote = SearchRemote(HomeRows(self.catalogue))
        self.preview = self.enterContext(patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview))
        self.external = self.enterContext(patch('tools.skin_unified_search._trakt_page'))
        self.remote.edit(402, 'Queue')
        self.action = self.remote.flush()
        self.assertEqual((self.action.state, self.action.cards), ('search_trakt', ()))
        self.first = self.remote.matching_lists()
        self.last = self.remote.jump_menu(Mock(side_effect=[9, 9]))
        self.assertEqual(self.remote.press('select').preview.cards[0][1], 100)
        self.assertEqual(self.remote.press('back'), self.last)
        self.assertEqual(self.remote.press('back'), self.action)
        self.profile.reset_mock()

    def test_reopening_needs_only_the_header_read_without_jump_or_trakt(self):
        self.assertEqual(self.remote.matching_lists(), self.last)
        self.assertEqual(self.profile.call_count, 2)
        self.preview.assert_called_once()
        self.assertEqual(self.remote.press('select').preview.cards[0][1], 100)
        self.external.assert_not_called()

    def test_reordered_match_tracks_the_id_and_removal_never_opens_a_neighbour(self):
        self.catalogue.revoke(55)
        shifted = self.remote.matching_lists()
        self.assertEqual((shifted.page, shifted.focus), (10, 8))
        self.assertEqual(shifted.labels[8], self.last.labels[9])
        self.assertEqual(self.remote.press('back'), self.action)
        self.catalogue.revoke(100)
        self.assertEqual(self.remote.matching_lists(), SearchView('selection_lost'))
        self.assertEqual(self.remote.press('select').state, 'input')
        self.preview.assert_called_once()
        self.external.assert_not_called()

    def test_retyping_same_query_discards_list_focus(self):
        self.remote.edit(402, 'Queue')
        self.assertEqual(self.remote.flush(), self.action)
        self.assertEqual(self.remote.matching_lists(), self.first)
        self.preview.assert_called_once()
        self.external.assert_not_called()
