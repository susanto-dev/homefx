"""Keep the guarded match order across a long local Jump, Find and media changes."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_search_filter_order as filters
from tools.skin_playlists import Playlist, Title
from tools.skin_search_remote import SearchView


class SearchJumpOrderTests(TestCase):
    def setUp(self):
        self.case = filters.SearchFilterOrderTests()
        self.addCleanup(self.case.doCleanups)

    def test_one_pass_to_the_last_page_then_find_and_refilter(self):
        for menu, probes in ((True, 18), (False, 8)):
            with self.subTest(menu=menu):
                remote = self.case.mixed(100)
                self.case.scan.reset_mock()
                self.case.probe.reset_mock()
                view = remote.pick_page(Mock(side_effect=[4, 9, 9])) if menu else remote.jump(500)
                self.assertEqual((view.page, view.card), (500, 0))
                hit = remote.find_title('movie 4999')
                self.assertEqual((hit.page, hit.card), (500, 17))
                movies = remote.filter_results(402)
                self.assertEqual((movies.page, movies.card), (250, 18))
                restored = remote.filter_results(401)
                self.assertEqual((restored.page, restored.card, restored.cards), (500, 17, hit.cards))
                self.assertEqual(self.case.probe.call_count, probes)
                self.case.scan.assert_called_once()

    def test_partial_tail_keeps_late_alias_at_earliest_identity(self):
        first = (Title('movie', 1, 'Other'),) + tuple(
            Title('movie', i, f'Night {i}') for i in range(2, 2001))
        last = (Title('show', 1, 'Night series'), Title('movie', 1, 'Night alias'))
        remote = self.case.open([Playlist(1, 'One', 'viewer', True, first),
                                 Playlist(2, 'Two', 'viewer', True, last)])
        self.case.scan.reset_mock()
        tail = remote.pick_page(Mock(return_value=1))
        self.assertEqual(tail.cards, (('show', 1, 'Night series'),))
        found = remote.find_title('alias')
        self.assertEqual((found.page, found.card), (1, 0))
        self.assertEqual(found.cards[0], ('movie', 1, 'Night alias'))
        self.case.scan.assert_called_once()

    def test_back_retains_only_the_count_and_keyboard_cancel_drops_the_order(self):
        remote = self.case.mixed(21)
        self.case.scan.reset_mock()
        for _ in range(2):
            self.assertEqual(remote.pick_page(Mock(return_value=-1)).page, 1)
            self.assertIsNone(remote._typing._order)
        self.case.scan.assert_called_once()
        remote.edit(401, 'Night')
        remote.flush()
        self.assertEqual(remote.pick_page(Mock(side_effect=[1, 0])).page, 101)
        self.assertIsNotNone(remote._typing._order)
        remote._typing.cancel()
        self.assertIsNone(remote._typing._order)
        self.assertEqual(remote.find_title('movie'), SearchView('selection_lost'))
