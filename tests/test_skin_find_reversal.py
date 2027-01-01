"""Compare distant matches without retaining an index of all hits."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_trakt_find as trakt

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class FindReversalTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        movies = tuple(Title('movie', i, f'Night {i}' + (' Straße' if i in (1, 5000, 10000) else ''))
                       for i in range(1, 10001))
        lists = [Playlist(i + 1, f'Row {i}', 'viewer', True, movies[i:i + 100]) for i in range(0, 10000, 100)]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.remote = SearchRemote(HomeRows(self.catalogue))
        self.remote.edit(402, 'Night')
        self.remote.flush()

    def test_reverse_after_details_and_wrap_without_reading_intervening_titles(self):
        remote = self.remote
        first = remote.find_title('STRASSE')
        middle = remote.find_next()
        self.assertEqual((middle.page, middle.card), (250, 19))
        self.assertEqual(remote.press('select').state, 'details')
        self.assertEqual(remote.press('back'), middle)
        self.probe.reset_mock()
        original = remote._find_items

        def verified_only():
            original()
            return object()  # No title access allowed on a reversal.

        with patch.object(remote, '_find_items', verified_only):
            self.assertEqual(remote.find_previous(), first)
            self.assertEqual(remote.find_title('Straße'), middle)
            self.assertEqual(self.probe.call_count, 8)
        last = remote.find_next()
        self.assertEqual((last.page, last.card), (500, 19))
        self.assertEqual(remote.find_next(), first)
        self.assertEqual(remote.find_previous(), last)
        self.assertEqual(remote.find_previous(), middle)
        self.assertEqual(remote.find_title('Night 123').cards[2][1], 123)

    def test_withdrawal_during_reverse_destination_check_clears_both_offsets(self):
        remote = self.remote
        remote.find_title('Straße')
        remote.find_previous()
        self.probe.reset_mock()

        def withdraw():
            if self.probe.call_count == 4:
                self.catalogue.revoke(1)
            return self.scope

        self.probe.side_effect = withdraw
        self.assertEqual(remote.find_next(), SearchView('selection_lost'))
        self.assertEqual(remote.find_previous(), SearchView('invalid'))

    def test_explicit_response_keeps_one_read_and_discards_offsets_on_edit(self):
        case = trakt.TraktFindTests()
        case.setUp()
        case.open()
        remote = case.remote
        first = remote.find_title('Encore')
        last = remote.find_previous()
        self.assertEqual(remote.find_next(), first)
        self.assertEqual(remote.find_previous(), last)
        self.assertEqual(remote.find_previous().page, 2)
        remote.edit(402, 'Night')
        remote.flush()
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        case.read.assert_called_once()
