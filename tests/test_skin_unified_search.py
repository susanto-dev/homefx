"""Mixed title searches, explicit fixture lookup and exact Back focus."""
from copy import copy
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_unified_search import local_search


class UnifiedSearchTests(TestCase):
    def setUp(self):
        self.scope = ('reader', 2)
        self.probe = Mock(return_value=self.scope)
        self.lists = (
            Playlist(1, 'Dunes', 'reader', True, (Title('movie', 1, 'Dust [B]'),)),
            Playlist(2, 'Peaks', 'writer', False, (Title('show', 1, 'Dust $INFO'),)),
            Playlist(3, 'Water', 'writer', True, (Title('movie', 2, 'Dust Glacier'),)),
        )
        self.catalogue = PlaylistCatalogue(*self.scope, self.lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.fixture = (Title('movie', 1, 'Dust [Moon]'), Title('show', 1, 'Dust $Lake'),
                        Title('movie', 2, 'Dawn'))

    def test_typing_miss_focus_and_back_never_start_lookup(self):
        with patch('tools.skin_unified_search._trakt_page') as lookup:
            local = local_search(self.rows, 103, 'Dust')
            self.assertEqual(local.cards, (('movie', 1, 'Dust (B)'), ('show', 1, 'Dust ＄INFO')))
            self.assertEqual(local.select(self.rows, 'show', 1).return_focus(self.rows), (local, 1))
            miss = local_search(self.rows, 401, 'Dawn')
            self.assertEqual(miss.cards, ())
            self.assertEqual(miss.search_trakt(self.rows, None), miss)
            self.assertIsNone(miss.back(self.rows))
            lookup.assert_not_called()
        result = miss.search_trakt(self.rows, self.fixture)
        self.assertEqual(result.cards, (('movie', 2, 'Dawn'),))
        self.assertEqual(result.back(self.rows), miss)

    def test_one_query_and_control_across_sources_without_blending_equal_ids(self):
        movie = ('movie', 1, 'Dust (Moon)')
        show = ('show', 1, 'Dust ＄Lake')
        for control, cards in ((401, (movie, show)), (402, (movie,)), (403, (show,))):
            local = local_search(self.rows, control, ' dUsT ')
            result = local.search_trakt(self.rows, self.fixture)
            self.assertEqual((result.source, result.query, result.control), ('trakt', local.query, control))
            self.assertEqual(result.cards, cards)
            self.assertEqual(local.source, 'local')
            self.assertEqual([item[:2] for item in local.cards], [item[:2] for item in cards])
            with patch('tools.skin_unified_search._trakt_page') as lookup:
                chosen = result.select(self.rows, *cards[-1][:2])
                self.assertEqual(chosen.card(self.rows), cards[-1])
                self.assertEqual(chosen.return_focus(self.rows), (result, len(cards) - 1))
                self.assertEqual(result.back(self.rows), local)
                lookup.assert_not_called()
        self.assertEqual(self.rows.settings(), ())

    def test_literal_punctuation_and_empty_lookup_do_not_fall_back(self):
        local = local_search(self.rows, 401, '[B]')
        self.assertEqual(len(local.cards), 1)
        result = local.search_trakt(self.rows, self.fixture)
        self.assertEqual(result.cards, ())
        self.assertEqual(result.source, 'trakt')
        self.assertEqual(result.back(self.rows), local)
        with self.assertRaises(PlaylistError):
            result.select(self.rows, 'movie', 1)

    def test_blank_or_cancelled_keyboard_never_probes_profile(self):
        for query in (None, '', '  '):
            self.assertIsNone(local_search(self.rows, 401, query))
        self.probe.assert_not_called()
        for control, query, page in ((401, 'a' * 129, 1), (401, 'a\n', 1), (201, 'Dust', 1),
                                     (True, 'Dust', 1), (401, 'Dust', True), (401, 'Dust', 501)):
            with self.assertRaises(PlaylistError):
                local_search(self.rows, control, query, page=page)

    def test_filter_precedes_page_and_back_remembers_both_pages(self):
        items = tuple(Title(kind, i, f'Dust {i}') for i in range(1, 1001) for kind in ('movie', 'show'))
        lists = [Playlist(1, 'Stack', 'reader', False, items)]
        rows = HomeRows(PlaylistCatalogue(*self.scope, lists, self.probe))
        local = local_search(rows, 403, 'dust', page=2)
        result = local.search_trakt(rows, items, page=50)
        self.assertEqual(result.cards[0], ('show', 981, 'Dust 981'))
        self.assertEqual(result.select(rows, 'show', 1000).return_focus(rows), (result, 19))
        self.assertEqual(result.page, 50)
        self.assertEqual(result.back(rows).page, 2)
        self.assertEqual(result.back(rows).cards[0], ('show', 21, 'Dust 21'))
        for kind, key in (('movie', 1000), ('show', 980), ('show', True)):
            with self.assertRaises(PlaylistError):
                result.select(rows, kind, key)

    def test_reject_bad_or_duplicate_hidden_tail_and_bad_bounds(self):
        local = local_search(self.rows, 403, 'dust')
        full = tuple(Title('show', i, 'Dust') for i in range(1, 21))
        hidden = (Title('movie', 1, 'Dawn'),)
        for fixture in (full + (None,), full + hidden + hidden, full * 101, list(full)):
            with self.assertRaisesRegex(PlaylistError, '^invalid_fixture$'):
                local.search_trakt(self.rows, fixture)
        for page in (True, 0, 101):
            with self.assertRaises(PlaylistError):
                local.search_trakt(self.rows, full, page=page)

    def test_mutated_page_and_boolean_ids_cannot_authorize_selection(self):
        local = local_search(self.rows, 401, 'Dust')
        for page in (local, local.search_trakt(self.rows, self.fixture)):
            movie, show = page.cards
            for cards in ((movie, movie), (show, movie), (('movie', True, movie[2]), show)):
                with self.assertRaises(PlaylistError):
                    replace(page, cards=cards).select(self.rows, 'movie', 1)
            with self.assertRaises(PlaylistError):
                page.select(self.rows, 'show', True)

    def test_withdrawal_loses_one_card_and_moves_other_by_identity(self):
        page = local_search(self.rows, 401, 'Dust')
        movie = page.select(self.rows, 'movie', 1)
        show = page.select(self.rows, 'show', 1)
        lookup = page.search_trakt(self.rows, self.fixture)
        self.catalogue.revoke(1)
        self.probe.reset_mock()
        self.assertFalse(movie._retained(self.rows))
        self.probe.assert_not_called()
        with self.assertRaises(PlaylistError):
            movie.return_focus(self.rows)
        fresh, focus = show.return_focus(self.rows)
        self.assertEqual((fresh.cards, focus), ((page.cards[1],), 0))
        self.assertEqual(lookup.back(self.rows), fresh)
        self.assertEqual(page.search_trakt(self.rows, None), fresh)

    def test_withdrawn_matching_name_cannot_be_replaced_by_another_alias(self):
        alias = Playlist(4, 'Valley', 'writer', False, (Title('movie', 1, 'Dust Valley'),))
        catalogue = PlaylistCatalogue(*self.scope, self.lists + (alias,), self.probe)
        rows = HomeRows(catalogue)
        page = local_search(rows, 401, 'Dust')
        chosen = page.select(rows, 'movie', 1)
        catalogue.revoke(1)
        self.assertIn(('movie', 1, 'Dust Valley'), local_search(rows, 401, 'Dust').cards)
        for read in (chosen.card, chosen.return_focus):
            with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
                read(rows)

    def test_refresh_invalidates_both_origins_even_if_labels_match(self):
        local = local_search(self.rows, 401, 'Dust')
        result = local.search_trakt(self.rows, self.fixture)
        selections = [page.select(self.rows, 'show', 1) for page in (local, result)]
        self.rows.refresh(PlaylistCatalogue(*self.scope, self.lists, self.probe))
        for selection in selections:
            self.assertFalse(selection._retained(self.rows))
            with self.assertRaises(PlaylistError):
                selection.card(self.rows)
        with self.assertRaises(PlaylistError):
            result.back(self.rows)
        with self.assertRaises(PlaylistError):
            local.search_trakt(self.rows, self.fixture)

    def test_profile_change_during_lookup_or_return_discards_page(self):
        for action in ('lookup', 'return'):
            probe = Mock(return_value=self.scope)
            rows = HomeRows(PlaylistCatalogue(*self.scope, self.lists, probe))
            local = local_search(rows, 401, 'Dust')
            chosen = local.search_trakt(rows, self.fixture).select(rows, 'movie', 1)
            probe.side_effect = [self.scope, ('reader', 3)]
            with self.assertRaisesRegex(PlaylistError, '^stale$'):
                if action == 'lookup':
                    local.search_trakt(rows, self.fixture)
                else:
                    chosen.return_focus(rows)
            self.assertFalse(chosen._retained(rows))

    def test_no_query_or_title_in_repr_or_fixed_errors(self):
        page = local_search(self.rows, 401, 'dUsT')
        result = page.search_trakt(self.rows, self.fixture)
        for value in (page, result, result.select(self.rows, 'movie', 1)):
            self.assertNotIn('dust', repr(value).casefold())
            with self.assertRaises(TypeError):
                copy(value)
        with self.assertRaisesRegex(PlaylistError, '^invalid_fixture$'):
            page.search_trakt(self.rows, ('dUsT',))
