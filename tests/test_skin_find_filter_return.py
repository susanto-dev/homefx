"""A visit to the unchanged filter cannot authorize an unrelated result."""
from unittest import TestCase
from unittest.mock import Mock

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class FindFilterReturnTests(TestCase):
    def open(self, trakt):
        titles = tuple(Title('movie', i, f'Night {i}' + (' Sky' if i in (3, 23, 1999) else ''))
                       for i in range(1, 2001))
        self.profile = Mock(return_value=('viewer', 4))
        self.catalogue = PlaylistCatalogue('viewer', 4, [Playlist(1, 'Films', 'viewer', True, titles)], self.profile)
        remote = SearchRemote(HomeRows(self.catalogue))
        remote.edit(402, 'Night')
        remote.flush()
        self.reader = Mock(return_value=titles)
        if trakt:
            remote.press('down')
            remote.search_trakt(read=self.reader, cancelled=lambda: False)
        remote.find_title('Sky')
        self.second = remote.find_next()
        self.assertEqual((self.second.page, self.second.card), (2, 2))
        return remote

    def test_return_to_the_same_filter_keeps_the_local_or_response_cursor(self):
        for trakt in (False, True):
            with self.subTest(trakt=trakt):
                remote = self.open(trakt)
                self.profile.reset_mock()
                bar = remote.press('up')
                self.assertEqual((bar.state, bar.card, bar.matched), ('filter', None, None))
                self.assertEqual(remote.find_next(), SearchView('invalid'))
                self.assertEqual(remote.flush(), bar)
                self.assertEqual(remote.press('down'), self.second)
                self.assertEqual(remote.find_next().page, 100)
                self.assertEqual(remote.find_previous(), self.second)
                self.assertEqual(self.reader.call_count, int(trakt))

    def test_miss_survives_filter_visit_and_cannot_open_an_unrelated_movie(self):
        for trakt in (False, True):
            for key in ('select', 'down'):
                with self.subTest(trakt=trakt, key=key):
                    remote = self.open(trakt)
                    miss = remote.find_title('absent')
                    remote.press('up')
                    self.assertEqual(remote.press(key), miss)
                    self.assertEqual(remote.press('select'), miss)
                    self.assertIsNone(remote.panel)
                    self.assertEqual(remote.press('right').card, 3)
                    self.assertEqual(self.reader.call_count, int(trakt))

    def test_changing_filter_or_losing_access_discards_the_cursor(self):
        for trakt in (False, True):
            remote = self.open(trakt)
            remote.press('up')
            remote.press('left')
            remote.press('down')
            self.assertEqual(remote.find_next(), SearchView('invalid'))
            remote = self.open(trakt)
            remote.press('up')
            self.profile.return_value = ('other', 5)
            self.assertEqual(remote.press('down'), SearchView('selection_lost'))
            self.assertEqual(remote.find_next(), SearchView('invalid'))
