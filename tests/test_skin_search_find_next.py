"""Advance Find in one guarded result without submitting the same text again."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_preview_find as preview
import test_skin_trakt_find as trakt
from tools import skin_unified_search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchFindNextTests(TestCase):
    def setUp(self):
        self.case = trakt.TraktFindTests()
        self.case.setUp()

    def test_local_three_hits_and_wrap_need_one_keyboard_submission_instead_of_four(self):
        case = self.case
        scope = ('viewer', 4)
        probe = Mock(return_value=scope)
        catalogue = PlaylistCatalogue(*scope, [Playlist(1, 'Movies', 'viewer', True, case.fixture)], probe)
        search = SearchRemote(HomeRows(catalogue))
        with (patch.object(catalogue, '_browse_order', wraps=catalogue._browse_order) as order,
              patch.object(catalogue, 'search_titles', wraps=catalogue.search_titles) as pages,
              patch.object(search, 'find_title', wraps=search.find_title) as keyboard):
            search.edit(402, 'Night')
            search.flush()
            repeated = [search.find_title('Encore') for _ in range(4)]
            self.assertEqual(keyboard.call_count, 4)
            self.assertEqual([view.page for view in repeated], [1, 2, 100, 1])
            keyboard.reset_mock()
            order.reset_mock()
            search.edit(402, 'Night')
            search.flush()
            probe.reset_mock()
            pages.reset_mock()
            first = search.find_title(' ENCORE ')
            self.assertEqual([first, *(search.find_next() for _ in range(3))], repeated)
            self.assertEqual((keyboard.call_count, order.call_count, probe.call_count), (1, 1, 14))
            pages.assert_not_called()

    def test_trakt_details_and_recording_return_keep_cycle_without_a_second_lookup(self):
        case = self.case
        remote = case.remote
        with patch.object(skin_unified_search, '_trakt_page', wraps=skin_unified_search._trakt_page) as scan:
            case.open()
            first = remote.find_title('Encore')
            second = remote.find_next()
            self.assertEqual((second.page, second.card), (2, 1))
            self.assertEqual(remote.press('select').state, 'details')
            self.assertEqual(remote.find_next(), SearchView('invalid'))
            self.assertEqual(remote.press('back'), second)
            third = remote.find_next()
            self.assertEqual((third.page, third.card), (100, 18))
            self.assertEqual(case.flow.request(remote.press('select').panel), 'accepted')
            handle = case.flow.source.local_callbacks
            self.assertEqual(remote.find_next(), SearchView('busy'))
            handle.callback('onPlayBackStopped')()
            self.assertEqual(remote.take_focus(handle), third)
            self.assertEqual(remote.find_next(), first)
            self.assertEqual(remote.press('back'), case.action)
            self.assertEqual(remote.find_next(), SearchView('invalid'))
            case.read.assert_called_once()
            scan.assert_called_once()

    def test_casefold_expansion_does_not_reenter_the_keyboard_or_change_the_search_label(self):
        needle = 'ß' * 128
        movies = tuple(Title('movie', i, f'Night {i} {needle}') for i in (1, 2))
        catalogue = PlaylistCatalogue('viewer', 4, [Playlist(1, 'Movies', 'viewer', True, movies)],
                                      lambda: ('viewer', 4))
        remote = SearchRemote(HomeRows(catalogue))
        remote.edit(402, 'Night')
        remote.flush()
        self.assertEqual(remote.find_title(needle).card, 0)
        following = remote.find_next()
        self.assertEqual((following.card, following.query_label), (1, 'Night'))
        self.assertNotIn(needle, repr(following))
        self.assertNotIn(needle.casefold(), repr(remote._find))

    def test_miss_edit_or_profile_loss_cannot_advance_a_previous_match(self):
        case = self.case
        remote = case.remote
        case.open()
        remote.find_title('Encore')
        miss = remote.find_title('absent')
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        self.assertEqual(remote.press('select'), miss)
        remote.find_title('Encore')
        remote.edit(402, 'Night')
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        remote.flush()
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        remote.find_title('Night 3')
        case.flow.probe.return_value = ('other', 5)
        self.assertEqual(remote.find_next(), SearchView('selection_lost'))
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        case.read.assert_called_once()

    def test_preview_advance_only_uses_its_own_filter_and_returns_to_local_results(self):
        flow = preview.PreviewFindTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        remote = SearchRemote(flow.rows)
        remote.edit(402, 'Night')
        card = remote.flush()
        header = remote.matching_lists()
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        remote.press('select')
        first = remote.find_title('Night 198')
        flow.read.reset_mock()
        following = remote.find_next()
        self.assertEqual(following.preview.cards[following.focus][:2], ('movie', 1980))
        flow.read.assert_called_once_with(21, 'movie', page=50)
        self.assertEqual(remote.press('select').state, 'details')
        self.assertEqual(remote.press('back'), following)
        last = remote.find_next()
        self.assertEqual((last.focus, last.preview.cards[last.focus][:2]), (10, ('movie', 1982)))
        self.assertEqual(remote.find_next(), first)
        self.assertEqual(remote.press('back'), header)
        self.assertEqual(remote.press('back'), card)
        self.assertEqual(remote.find_next(), SearchView('invalid'))
