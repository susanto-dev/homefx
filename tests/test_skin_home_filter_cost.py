"""Retain the alternate list position only while the same Home title has focus."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_remote as home
from tools.skin_playlists import Playlist, Title


class HomeFilterCostTests(TestCase):
    def setUp(self):
        case = self.case = home.RemoteTests()
        case.setUp()
        cards = tuple(Title(kind, i, f'{kind} {i}') for i in range(1, 1001) for kind in ('show', 'movie'))
        case.load([Playlist(1, 'Mixed', 'viewer', True, cards)])
        case.press('down')
        self.remote = case.remote
        self.remote.find_title('movie 999')
        source = case.catalogue
        self.locate = self.enterContext(patch.object(source, '_preview_offset', wraps=source._preview_offset))
        self.read = self.enterContext(patch.object(source, 'preview', wraps=source.preview))
        self.original = source.current
        self.probe = self.enterContext(patch.object(source, 'current', wraps=source.current))

    def test_ten_switches_keep_live_checks_and_one_scan(self):
        for _ in range(5):
            movies = self.remote.filter_row(202)
            mixed = self.remote.filter_row(201)
            self.assertEqual(self.case.position(movies), (202, 1, 50, 18, 'movie', 999))
            self.assertEqual(self.case.position(mixed), (201, 1, 100, 17, 'movie', 999))
        self.assertEqual((self.locate.call_count, self.read.call_count, self.probe.call_count), (1, 10, 100))
        self.assertEqual(self.case.press('select', 'back'), mixed)
        self.assertEqual(self.remote.filter_row(202), movies)
        self.locate.assert_called_once()

    def test_filtered_find_supplies_mixed_position_but_manual_moves_drop_it(self):
        self.remote.filter_row(202)
        self.locate.reset_mock()
        self.remote.find_title('movie 1')
        self.remote.find_previous()
        self.assertEqual(self.case.position(self.remote.filter_row(201))[-3:], (19, 'movie', 1000))
        self.locate.assert_not_called()
        self.case.press('left')
        self.assertEqual(self.case.position(self.remote.filter_row(203))[-3:], (19, 'show', 1000))
        self.locate.assert_called_once()

    def test_access_loss_at_reused_offset_prevents_page_read(self):
        self.remote.filter_row(202)
        self.read.reset_mock()
        self.probe.reset_mock()

        def check():
            if self.probe.call_count == 4:
                self.case.catalogue.revoke(1)
            return self.original()

        self.probe.side_effect = check
        self.assertEqual(self.remote.filter_row(201).state, 'selection_lost')
        self.read.assert_not_called()
