"""Find within the current local Search query, including deep and aliased results."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_search_jump as jumps
import test_skin_search_remote as remote
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class LocalFindTests(TestCase):
    def test_one_find_reaches_result_1981_without_intermediate_pages(self):
        case = jumps.SearchJumpTests()
        case.setUp()
        search = case.remote
        with (patch.object(case.catalogue, 'search_titles', wraps=case.catalogue.search_titles) as read,
              patch.object(case.catalogue, '_browse_order', wraps=case.catalogue._browse_order) as order):
            case.probe.reset_mock()
            for _ in range(1980):
                target = search.press('right')
            self.assertEqual((read.call_count, case.probe.call_count), (99, 3960))
            search.jump(1)
            read.reset_mock()
            case.probe.reset_mock()
            self.assertEqual(search.find_title('  NIGHT 1981  '), replace(target, matched=True))
            self.assertEqual(case.probe.call_count, 4)
            self.assertEqual(search.find_title('1983').card, 2)
            self.assertEqual(search.find_title('Night 1').page, 1)
            read.assert_not_called()
            order.assert_called_once()

    def test_details_and_recording_return_keep_exact_local_hit_and_repeat_order(self):
        case = remote.SearchRemoteTests()
        case.setUp()
        case.type_query(402)
        find = case.remote.find_title
        first = find('Night 3')
        second = find('night 3')
        self.assertEqual((first.page, first.card, second.page, second.card), (1, 2, 2, 9))
        self.assertEqual(case.press('select', 'back'), second)
        self.assertEqual(case.request(case.press('select').panel), 'accepted')
        handle = case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(case.remote.take_focus(handle), second)
        self.assertEqual(find('Night 3').card, 10)
        case.reader.assert_called_once()

    def test_local_find_respects_first_matching_alias_and_kind_not_whole_catalogue(self):
        probe = Mock(return_value=('viewer', 4))
        items = (Title('movie', 1, 'Different'), Title('show', 1, 'Night Show'),
                 Title('movie', 2, 'Night Last'))
        lists = [Playlist(1, 'One', 'viewer', True, items),
                 Playlist(2, 'Two', 'viewer', True, (Title('movie', 1, 'Night First'),))]
        search = SearchRemote(HomeRows(PlaylistCatalogue('viewer', 4, lists, probe)))
        search.edit(402, 'Night')
        search.flush()
        first = search.find_title('first')
        self.assertEqual(first.cards[first.card], ('movie', 1, 'Night First'))
        for needle in ('different', 'show'):
            miss = search.find_title(needle)
            self.assertEqual(miss, replace(first, matched=False))
            self.assertEqual(search.press('select'), miss)
        self.assertEqual(search.find_title('last').card, 1)
        self.assertEqual(search.find_title('first'), first)

    def test_withdrawal_during_scan_or_jump_discards_the_selection(self):
        for tick in (2, 4):
            with self.subTest(tick=tick):
                case = jumps.SearchJumpTests()
                case.setUp()
                case.probe.reset_mock()

                def withdraw():
                    if case.probe.call_count == tick:
                        case.catalogue.revoke(5)
                    return case.scope

                case.probe.side_effect = withdraw
                self.assertEqual(case.remote.find_title('1981'), SearchView('selection_lost'))
                self.assertEqual(case.remote.press('select'), SearchView('input'))

    def test_changed_membership_on_details_return_restarts_find_on_the_surviving_order(self):
        case = remote.SearchRemoteTests()
        case.setUp()
        case.type_query(401)
        first = case.remote.find_title('Night 3')
        case.press('select')
        case.catalogue.revoke(6)
        self.assertEqual(case.press('back'), replace(first, matched=None))
        self.assertEqual(case.remote.find_title('Night 3'), first)
        second = case.remote.find_title('Night 3')
        self.assertEqual(second.cards[second.card], ('movie', 30, 'Night 30'))
        self.assertFalse(case.remote.find_title('Series').matched)
