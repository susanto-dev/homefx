"""A complete set of distinct matches is already in catalogue order."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_search_filter_order as filters
from tools.skin_playlists import Playlist, Title


class DenseJumpTests(TestCase):
    def setUp(self):
        self.case = filters.SearchFilterOrderTests()
        self.addCleanup(self.case.doCleanups)

    def test_back_and_confirm_need_no_second_identity_walk(self):
        remote = self.case.mixed(100)
        source = self.case.catalogue
        with patch.object(source, '_cards_only', wraps=source._cards_only) as resolve:
            self.case.probe.reset_mock()
            self.assertEqual(remote.pick_page(Mock(return_value=-1)).page, 1)
            self.assertEqual(self.case.probe.call_count, 8)
            self.assertIsNone(remote._typing._order)
            resolve.assert_not_called()

            remote.edit(401, 'Night')
            remote.flush()
            resolve.reset_mock()
            self.case.probe.reset_mock()
            view = remote.pick_page(Mock(side_effect=[4, 9, 9]))
            self.assertEqual(self.case.probe.call_count, 12)
            self.assertEqual(view.cards[-2:], (('show', 5000, 'Night show 5000'),
                                               ('movie', 5000, 'Night movie 5000')))
            resolve.assert_not_called()

    def test_a_single_duplicate_or_excluded_title_still_requires_projection(self):
        first = tuple(Title('movie', n, f'Night {n}') for n in range(1, 2001))
        last = Title('movie', 2002, 'Night last')
        for extra in (Title('movie', 1, 'Night duplicate'), Title('movie', 2001, 'Other')):
            with self.subTest(name=extra.title):
                remote = self.case.open([Playlist(1, 'One', 'viewer', True, first),
                                         Playlist(2, 'Two', 'viewer', True, (extra, last))])
                tail = remote.pick_page(Mock(return_value=1))
                self.assertEqual(tail.cards, (('movie', 2002, 'Night last'),))
                self.assertEqual(remote.jump(1).cards[0], ('movie', 1, 'Night 1'))
