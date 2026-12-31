"""Bound repeated remote input on a synthetic local title search."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchBoundaryTests(TestCase):
    def setUp(self):
        self.access = Mock(return_value=('viewer', 1))
        movies = tuple(Title('movie', i, f'Night {i}') for i in range(1, 41))
        shows = tuple(Title('show', i, f'Night Show {i}') for i in range(1, 44))
        self.catalogue = PlaylistCatalogue('viewer', 1, (
            Playlist(1, 'Film', 'viewer', True, movies),
            Playlist(2, 'TV', 'viewer', True, shows)), self.access)
        self.remote = SearchRemote(HomeRows(self.catalogue))
        self.remote.edit(402, 'night')
        self.first = self.remote.flush()
        self.remote.jump(2)
        for _ in range(19):
            self.last = self.remote.press('right')

    def test_full_tail_needs_one_probe_across_held_key_and_cancelled_jump(self):
        with (patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scan,
              patch.object(skin_unified_search, '_trakt_page') as lookup):
            self.access.reset_mock()
            for _ in range(5):
                self.assertEqual(self.remote.press('right'), self.last)
            self.assertEqual(self.access.call_count, 10)
            prompt = Mock(return_value=-1)
            self.assertEqual(self.remote.pick_page(prompt), self.last)
            prompt.assert_called_once_with(('Page 1 · 1–20', 'Page 2 · 21–40'), 1)
            self.assertEqual(scan.call_count, 1)
            lookup.assert_not_called()
        self.assertEqual(self.remote.press('select').panel.title, 'Night 40')
        self.assertEqual(self.remote.press('back'), self.last)
        self.remote.press('down')
        self.remote.press('select', fixture=(Title('movie', 82, 'Night extra'),))
        self.remote.press('back')
        self.assertEqual(self.remote.press('up'), self.last)

    def test_cancelled_menu_count_survives_page_moves_but_not_filter_or_edit(self):
        self.remote.jump(1)
        with patch.object(self.catalogue, '_title_count', wraps=self.catalogue._title_count) as count:
            for _ in range(5):
                self.remote.pick_page(lambda *_: -1)
            self.remote.jump(2)
            self.assertEqual(self.remote.press('right'), self.last)
            self.remote.pick_page(lambda *_: -1)
            self.assertEqual(count.call_count, 1)
        self.remote.press('up')
        self.remote.press('right')
        self.remote.press('down')
        self.assertEqual(self.remote.jump(3).cards[-1][1], 43)
        self.remote.edit(401, 'night')
        self.remote.flush()
        self.assertEqual(self.remote.jump(5).cards[-1][1], 43)

    def test_known_boundary_still_checks_access_and_withdrawal(self):
        self.remote.press('right')
        self.catalogue.revoke(2)
        self.assertEqual(self.remote.press('right'), SearchView('selection_lost'))
        self.remote.edit(402, 'night')
        self.remote.flush()
        self.remote.pick_page(lambda *_: -1)
        self.access.return_value = ('other', 2)
        self.assertEqual(self.remote.jump(3), SearchView('selection_lost'))

    def test_distant_miss_cannot_hide_intermediate_pages(self):
        self.assertEqual(self.remote.jump(1).page, 1)
        self.assertEqual(self.remote.jump(500).page, 1)
        self.assertEqual(self.remote.jump(2), self.last)
