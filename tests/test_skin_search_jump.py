"""Page jumps in a transient offline Search with fabricated titles."""
from itertools import repeat
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchJumpTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        self.movies = tuple(Title('movie', i, f'Night {i}') for i in range(1, 1984))
        listing = Playlist(5, 'Night', 'viewer', True, self.movies)
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], self.probe)
        self.remote = SearchRemote(HomeRows(self.catalogue))
        self.remote.edit(402, ' Night ')
        self.first = self.remote.flush()

    def test_jump_to_result_1981_matches_single_steps_without_intermediate_reads(self):
        with (patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as read,
              patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan):
            self.probe.reset_mock()
            target = self.remote.jump(100)
            self.assertEqual((target.page, target.card, target.cards[0][1]), (100, 0, 1981))
            self.assertEqual((read.call_count, self.probe.call_count), (1, 2))
            self.assertEqual(self.remote.jump(1), self.first)
            self.probe.reset_mock()
            read.reset_mock()
            for _ in range(1980):
                view = self.remote.press('right')
            self.assertEqual(view, target)
            self.assertEqual((read.call_count, self.probe.call_count), (99, 3960))
            scan.assert_not_called()

    def test_filtered_response_jumps_once_and_back_restores_local_slot(self):
        self.remote.press('right')
        local = self.remote.jump(45)
        self.assertEqual((local.page, local.card, local.cards[1][1]), (45, 1, 882))
        action = self.remote.press('down')
        self.assertEqual(self.remote.jump(2), SearchView('invalid'))
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            fixture = (Title('show', 7, 'Night Sky'),) + self.movies
            self.remote.press('select', fixture=fixture)
            self.probe.reset_mock()
            target = self.remote.jump(100)
            self.assertEqual(self.probe.call_count, 2)
            self.assertEqual((target.source, target.control, target.query, target.cards[0][1]),
                             ('trakt', 402, ' Night ', 1981))
            self.assertEqual(self.remote.press('select').panel.title, 'Night 1981')
            self.assertEqual(self.remote.jump(1), SearchView('invalid'))
            self.assertEqual(self.remote.press('back'), target)
            self.assertEqual(self.remote.jump(1).cards, self.first.cards)
            self.assertEqual(self.remote.press('back'), action)
            self.assertEqual(self.remote.press('up'), local)
            scan.assert_called_once()

    def test_short_page_cancel_and_missing_page_preserve_selectable_focus(self):
        for _ in range(5):
            self.remote.press('right')
        last = self.remote.jump(100)
        self.assertEqual((last.card, last.cards[last.card][1]), (2, 1983))
        self.assertEqual(self.remote.jump(101), last)
        self.assertEqual(self.remote.jump(None), last)
        self.assertEqual(self.remote.press('select').panel.title, 'Night 1983')
        self.remote.press('back')
        self.remote.press('down')
        result = self.remote.press('select', fixture=self.movies[:25])
        self.assertEqual(self.remote.jump(100), result)
        self.assertEqual(self.remote.press('select').panel.title, 'Night 1')
        self.remote.press('back')
        self.remote.edit(402, None)
        self.assertEqual(self.remote.jump(2), SearchView('invalid'))
        self.assertEqual(self.remote.flush(), SearchView('input'))

    def test_list_and_invalid_jumps_cannot_replace_title_focus(self):
        for page in (True, 0, -1, 501, 2.0, '2'):
            self.assertEqual(self.remote.jump(page), SearchView('invalid'))
        self.assertEqual(self.remote.matching_lists().state, 'list')
        self.assertEqual(self.remote.jump(3), SearchView('invalid'))
        self.assertEqual(self.remote.press('back'), self.first)

    def test_withdrawal_during_jump_clears_cards_even_if_another_key_arrives(self):
        def revoke():
            yield self.scope
            nested.append(self.remote.jump(3))
            self.catalogue.revoke(5)
            yield from repeat(self.scope)

        nested = []
        self.probe.side_effect = revoke()
        self.assertEqual(self.remote.jump(2), SearchView('selection_lost'))
        self.assertEqual(nested, [SearchView('busy')])
        self.remote.edit(402, 'Night')
        self.assertEqual(self.remote.flush().state, 'search_trakt')

    def test_profile_change_blocks_response_jump(self):
        self.remote.press('down')
        self.remote.press('select', fixture=self.movies)
        self.probe.return_value = ('other', 5)
        self.assertEqual(self.remote.jump(100), SearchView('selection_lost'))
        self.assertEqual(self.remote.press('select'), SearchView('input'))
