"""Keep filtered Search preview work bounded without weakening profile checks."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote


class PreviewTraversalTests(TestCase):
    def setUp(self):
        self.scope = 'viewer', 4
        self.profile = Mock(return_value=self.scope)
        self.items = tuple(Title(kind, n, f'Title {n}') for n in range(1, 1001) for kind in ('movie', 'show'))
        listing = Playlist(8, 'Collection', 'viewer', True, self.items)
        movies = Playlist(9, 'Other', 'viewer', True, self.items[::2])
        self.catalogue = PlaylistCatalogue(*self.scope, [listing, movies], self.profile)
        self.visits = 0

        def observe(items):
            for title in items:
                self.visits += 1
                yield title

        self.enterContext(patch('tools.skin_playlists.iter', observe, create=True))

    def test_filtered_round_trip_advances_only_to_last_requested_movie(self):
        search = SearchRemote(HomeRows(self.catalogue))
        search.edit(402, 'Collection')
        card = search.flush()
        header = search.matching_lists()
        self.assertEqual(self.catalogue._filtered, {})
        self.profile.reset_mock()
        first = search.press('select')
        self.assertEqual(self.visits, 39)
        for page in range(2, 51):
            view = search.press('right')
            self.assertEqual((view.page, view.preview.cards[-1][:2]), (page, ('movie', page * 20)))
        self.assertEqual(self.visits, 1999)
        for _ in range(49):
            view = search.press('left')
        self.assertEqual(view, first)
        self.assertEqual(self.visits, 1999)
        self.assertEqual(self.profile.call_count, 99 * 4)
        self.assertEqual(search.press('back'), header)
        self.assertEqual(search.press('back'), card)

    def test_switching_filter_reuses_read_prefix_without_combining_kinds(self):
        self.assertEqual(self.catalogue.preview(8, 'show', page=20), self.items[761:800:2])
        self.assertEqual(self.visits, 800)
        self.assertEqual(self.catalogue.preview(8, 'movie', page=20), self.items[760:800:2])
        self.assertEqual(self.visits, 800)
        self.assertEqual(self.catalogue.preview(8, 'movie', page=51), ())
        self.assertEqual(self.visits, 800)
        self.assertEqual(self.catalogue.preview(8, 'movie', page=50), self.items[1960::2])
        self.assertEqual(self.catalogue.preview(8, 'show', page=50), self.items[1961::2])
        self.assertEqual(self.visits, 2000)
        with self.assertRaises(TypeError):
            copy(self.catalogue._filtered[8])

    def test_unfiltered_and_uniform_previews_never_allocate_filtered_rows(self):
        self.assertEqual(self.catalogue.preview(8, page=100), self.items[-20:])
        self.assertEqual(self.catalogue.preview(9, 'movie', page=50), self.items[1960::2])
        self.assertEqual(self.catalogue.preview(9, 'show'), ())
        self.assertEqual(self.catalogue._filtered, {})
        self.assertEqual(self.profile.call_count, 6)

    def test_withdrawal_at_second_probe_retires_index_before_reuse(self):
        self.catalogue.preview(8, 'movie', page=50)

        def revoke():
            if self.profile.call_count == 4:
                self.catalogue.revoke(8)
            return self.scope

        self.profile.side_effect = revoke
        self.assertIsNone(self.catalogue.preview(8, 'show', page=10))
        self.assertEqual(self.catalogue._filtered, {})
        self.assertIsNone(self.catalogue.preview(8, 'movie'))
        self.assertEqual(self.catalogue.preview(9, 'movie'), self.items[:40:2])

    def test_profile_replacement_discards_even_a_fully_indexed_result(self):
        self.catalogue.preview(8, 'show', page=50)
        self.profile.side_effect = [self.scope, ('other', 5)]
        with self.assertRaises(PlaylistError):
            self.catalogue.preview(8, 'movie')
        self.assertEqual(self.catalogue._filtered, {})
