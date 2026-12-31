"""Offline keyboard turns and explicit synthetic Search Trakt actions."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_typing import TypingSearch


class TypingSearchTests(TestCase):
    def setUp(self):
        self.scope = ('reader', 2)
        self.probe = Mock(return_value=self.scope)
        self.lists = (
            Playlist(1, 'Shore', 'reader', True, (Title('movie', 1, 'Sand'),)),
            Playlist(2, 'Valley', 'writer', False, (Title('show', 1, 'Sandstone'),)),
            Playlist(3, 'Hills', 'writer', True, (Title('show', 2, 'Sandcastle'),)),
        )
        self.catalogue = PlaylistCatalogue(*self.scope, self.lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.tab = TypingSearch(self.rows)
        self.fixture = (Title('movie', 1, 'Sand Dunes'), Title('show', 1, 'Sand [Lake]'),
                        Title('movie', 2, 'Rain'))

    def test_final_probe_withdrawal_relocates_the_exact_surviving_title(self):
        self.tab.edit(401, 'Sand')
        current = self.tab.flush().select(self.rows, 'show', 1)
        self.probe.reset_mock()

        def revoke():
            if self.probe.call_count == 2:
                self.catalogue.revoke(1)
            return self.scope

        self.probe.side_effect = revoke
        page, slot = current.return_focus(self.rows)
        self.assertEqual((page.cards, slot), ((('show', 1, 'Sandstone'),), 0))
        self.catalogue.revoke(2)
        with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
            current.return_focus(self.rows)

    def test_edited_display_cannot_redirect_an_existing_choice_or_its_return(self):
        self.tab.edit(401, 'Sand')
        page = self.tab.flush()
        chosen = page.select(self.rows, 'movie', 1)
        object.__setattr__(page, 'cards', (('movie', 1, 'Substitute'),))
        with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
            page.select(self.rows, 'movie', 1)
        self.assertEqual(chosen.card(self.rows), ('movie', 1, 'Sand'))

    def test_one_local_read_per_turn_with_latest_text_and_filter(self):
        tab = self.tab
        with (patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as local,
              patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan):
            for text in ('S', 'Sa', 'San', 'Sand'):
                tab.edit(401, text)
            tab.edit(403, ' sAnD ')
            self.probe.assert_not_called()
            first = tab.flush()
            self.assertEqual((first.source, first.query, first.control, first.page),
                             ('local', ' sAnD ', 403, 1))
            self.assertEqual(first.cards, (('show', 1, 'Sandstone'),))
            self.assertIsNone(tab.flush())
            self.assertEqual((local.call_count, self.probe.call_count, scan.call_count), (1, 2, 0))
            remote = tab.search_trakt(self.fixture)
            self.assertEqual((remote.query, remote.control, remote.cards),
                             (' sAnD ', 403, (('show', 1, 'Sand (Lake)'),)))
            self.assertEqual((local.call_count, self.probe.call_count, scan.call_count), (1, 4, 1))
            with self.assertRaises(PlaylistError):
                tab.search_trakt(self.fixture)
            self.catalogue.revoke(2)
            self.assertEqual(tab.back().cards, ())
            self.assertIsNone(tab.back())
            self.assertEqual((local.call_count, self.probe.call_count, scan.call_count), (2, 6, 1))

    def test_miss_needs_an_explicit_action_and_pending_edit_cannot_use_old_query(self):
        tab = self.tab
        tab.edit(103, 'Sand')
        tab.flush()
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            tab.edit(402, 'Rain')
            with self.assertRaises(PlaylistError):
                tab.search_trakt(self.fixture)
            miss = tab.flush()
            self.assertEqual(miss.cards, ())
            self.assertEqual(tab.search_trakt(None), miss)
            scan.assert_not_called()
            self.assertEqual(tab.search_trakt(self.fixture).cards, (('movie', 2, 'Rain'),))
            scan.assert_called_once()

    def test_cancel_blank_or_invalid_edit_drops_pending_work_without_a_probe(self):
        for text in (None, '', '   '):
            self.tab.edit(401, 'Sand')
            self.tab.edit(401, text)
            self.assertIsNone(self.tab.flush())
        for control, text in ((True, 'Sand'), (304, 'Sand'), (401, 1), (401, 'x' * 129), (401, '\n')):
            self.tab.edit(401, 'Sand')
            with self.assertRaisesRegex(PlaylistError, '^invalid_search$'):
                self.tab.edit(control, text)
            self.assertIsNone(self.tab.flush())
        self.tab.edit(401, 'Sand')
        self.assertNotIn('Sand', repr(self.tab))
        with self.assertRaises(TypeError):
            copy(self.tab)
        self.tab.cancel()
        self.assertIsNone(self.tab.flush())
        self.probe.assert_not_called()
        self.assertEqual(self.rows.settings(), ())

    def test_repeated_text_still_retires_earlier_page_details_and_return_target(self):
        self.tab.edit(401, 'Sand')
        page = self.tab.flush()
        chosen = page.select(self.rows, 'show', 1)
        restored, focus = chosen.return_focus(self.rows)
        self.assertEqual((restored, focus), (page, 1))
        self.tab.edit(401, 'Sand')
        self.assertEqual(self.tab.flush().cards, page.cards)
        self.probe.reset_mock()
        for old in (page, restored):
            with self.assertRaisesRegex(PlaylistError, '^stale$'):
                old.select(self.rows, 'show', 1)
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            chosen.return_focus(self.rows)
        self.probe.assert_not_called()

    def test_edit_during_probe_suppresses_old_turn_and_defers_new_read(self):
        nested = []

        def probes():
            yield self.scope
            self.tab.edit(401, 'Rain')
            self.tab.edit(402, 'Sand')
            nested.append(self.tab.flush())
            yield self.scope
            yield self.scope
            yield self.scope

        self.probe.side_effect = probes()
        self.tab.edit(401, 'Sand')
        self.assertIsNone(self.tab.flush())
        self.assertEqual(nested, [None])
        self.assertEqual(self.probe.call_count, 2)
        self.assertEqual(self.tab.flush().cards, (('movie', 1, 'Sand'),))
        self.assertEqual(self.probe.call_count, 4)

    def test_cancel_during_read_or_details_return_cannot_restore_local_cards(self):
        def cancel():
            self.tab.cancel()
            return self.scope

        self.tab.edit(401, 'Sand')
        self.probe.side_effect = cancel
        self.assertIsNone(self.tab.flush())
        self.probe.side_effect = None
        self.tab.edit(401, 'Sand')
        chosen = self.tab.flush().select(self.rows, 'movie', 1)
        self.probe.side_effect = cancel
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            chosen.return_focus(self.rows)
        with self.assertRaises(PlaylistError):
            self.tab.search_trakt(self.fixture)

    def test_edit_retires_fixture_and_details_then_returns_to_local_only(self):
        self.tab.edit(401, 'Sand')
        local = self.tab.flush()
        remote = self.tab.search_trakt(self.fixture)
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            local.select(self.rows, 'movie', 1)
        chosen = remote.select(self.rows, 'show', 1)
        self.tab.edit(402, 'Sa')
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            chosen.return_focus(self.rows)
        current = self.tab.flush()
        self.assertEqual((current.source, current.cards), ('local', (('movie', 1, 'Sand'),)))
        self.assertIsNone(self.tab.back())

    def test_browse_one_response_and_restore_the_original_local_filter(self):
        fixture = tuple(Title(kind, i, f'Sand {i}') for i in range(1, 22)
                        for kind in ('show', 'movie'))
        self.tab.edit(403, 'Sand')
        local = self.tab.flush()
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            with self.assertRaises(PlaylistError):
                self.tab.next_page()
            self.tab.search_trakt(fixture)
            movies = self.tab.change_filter(402)
            last = self.tab.next_page()
            self.assertEqual(last.cards, (('movie', 21, 'Sand 21'),))
            self.assertEqual(last.select(self.rows, 'movie', 21).return_focus(self.rows), (last, 0))
            self.assertEqual(self.tab.previous_page(), movies)
            self.assertEqual(self.tab.back(), local)
            scan.assert_called_once()

    def test_edit_during_explicit_lookup_cannot_reopen_old_response(self):
        self.tab.edit(401, 'Sand')
        self.tab.flush()

        def probes():
            yield self.scope
            self.tab.edit(402, 'Rain')
            yield self.scope
            yield self.scope
            yield self.scope

        self.probe.side_effect = probes()
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.tab.search_trakt(self.fixture)
        self.assertEqual(self.tab.flush().query, 'Rain')

    def test_refresh_before_flush_or_profile_loss_during_flush_expires_input(self):
        self.tab.edit(401, 'Sand')
        self.rows.refresh(PlaylistCatalogue(*self.scope, self.lists, self.probe))
        self.probe.reset_mock()
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.tab.flush()
        self.probe.assert_not_called()
        tab = TypingSearch(self.rows)
        tab.edit(401, 'Sand')
        self.probe.side_effect = [self.scope, ('reader', 3)]
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            tab.flush()
        self.assertIsNone(tab.flush())
        with self.assertRaises(PlaylistError):
            tab.search_trakt(self.fixture)

    def test_local_paging_and_back_after_explicit_action_remain_bound_to_controller(self):
        items = tuple(Title('movie', i, f'Sand {i}') for i in range(1, 24))
        source = PlaylistCatalogue(*self.scope, [Playlist(4, 'Dunes', 'reader', True, items)], self.probe)
        rows = HomeRows(source)
        tab = TypingSearch(rows)
        tab.edit(402, 'Sand')
        first = tab.flush()
        with self.assertRaises(PlaylistError):
            first.search_trakt(rows, self.fixture)
        second = tab.local_page(2)
        self.assertEqual(len(second.cards), 3)
        with self.assertRaises(PlaylistError):
            first.select(rows, 'movie', 1)
        self.assertEqual(tab.search_trakt(self.fixture).source, 'trakt')
        self.assertEqual(tab.back(), second)
        self.assertEqual(tab.local_page(1), first)

    def test_selection_from_nested_input_wins_over_earlier_selection(self):
        self.tab.edit(401, 'Sand')
        page = self.tab.flush()
        selected = []

        def probe():
            self.probe.side_effect = None
            selected.append(page.select(self.rows, 'show', 1))
            return self.scope

        self.probe.side_effect = probe
        with self.assertRaises(PlaylistError):
            page.select(self.rows, 'movie', 1)
        self.assertEqual(selected[0].return_focus(self.rows), (page, 1))

    def test_final_probe_on_trakt_back_rebuilds_after_withdrawal(self):
        self.tab.edit(401, 'Sand')
        local = self.tab.flush()
        response = self.tab.search_trakt(self.fixture)
        self.probe.reset_mock()

        def withdraw():
            if self.probe.call_count == 2:
                self.catalogue.revoke(1)
            return self.scope

        self.probe.side_effect = withdraw
        with patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as scan:
            restored = response.back(self.rows)
            self.assertEqual(restored.cards, (('show', 1, 'Sandstone'),))
            scan.assert_called_once()
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            local.select(self.rows, 'show', 1)

    def test_same_size_refresh_during_trakt_back_expires_the_projection(self):
        self.tab.edit(401, 'Sand')
        self.tab.flush()
        self.tab.search_trakt(self.fixture)
        replacement = PlaylistCatalogue(*self.scope, self.lists, self.probe)
        self.probe.reset_mock()

        def refresh():
            if self.probe.call_count == 2:
                self.rows.refresh(replacement)
            return self.scope

        self.probe.side_effect = refresh
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.tab.back()
        self.assertIsNone(self.tab.back())

    def test_edit_during_trakt_back_supersedes_local_return(self):
        self.tab.edit(401, 'Sand')
        self.tab.flush()
        response = self.tab.search_trakt(self.fixture)

        def edit():
            self.probe.side_effect = None
            self.tab.edit(403, 'stone')
            return self.scope

        self.probe.side_effect = edit
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            response.back(self.rows)
        self.assertEqual(self.tab.flush().cards, (('show', 1, 'Sandstone'),))

    def test_back_from_fixture_page_binds_restored_local_results_to_next_edit(self):
        tab = self.tab
        tab.edit(401, 'Sand')
        tab.flush()
        response = tab.search_trakt(self.fixture)
        restored = response.back(self.rows)
        details = restored.select(self.rows, 'movie', 1)
        self.assertEqual(details.return_focus(self.rows), (restored, 0))
        tab.edit(401, 'Rain')
        self.assertEqual(tab.flush().cards, ())
        with self.assertRaises(PlaylistError):
            restored.select(self.rows, 'movie', 1)
        with self.assertRaises(PlaylistError):
            details.return_focus(self.rows)
