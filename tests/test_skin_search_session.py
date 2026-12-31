"""Remote paging over one in-memory response, with no inactive local reads."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_session import SearchSession


class SearchSessionTests(TestCase):
    def setUp(self):
        self.scope = ('reader', 2)
        self.probe = Mock(return_value=self.scope)
        local = tuple(Title('show', i, f'Sand {i}') for i in range(1, 22))
        self.lists = (Playlist(7, 'Private', 'reader', True, local),)
        self.catalogue = PlaylistCatalogue(*self.scope, self.lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.local = search.local_search(self.rows, 403, ' sAnD ', page=2)
        self.session = SearchSession(self.local)
        self.fixture = tuple(Title(kind, i, f'Sand [{i}]') for i in range(1, 22)
                             for kind in ('movie', 'show')) + (Title('movie', 22, 'Rain'),)

    def test_filter_before_paging_and_details_restore_exact_identity(self):
        rows, session = self.rows, self.session
        with (patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan,
              patch.object(self.catalogue, 'search_titles') as local):
            shows = session.search_trakt(rows, self.fixture)
            self.assertEqual((shows.control, shows.page, len(shows.cards)), (403, 1, 20))
            self.assertEqual(session.previous_page(rows), shows)
            last = session.next_page(rows)
            self.assertEqual(last.cards, (('show', 21, 'Sand (21)'),))
            self.assertEqual(session.next_page(rows), last)
            self.assertEqual(session.change_filter(rows, 403), last)
            movies = session.change_filter(rows, 402)
            self.assertEqual((movies.page, movies.cards[-1]), (1, ('movie', 20, 'Sand (20)')))
            self.assertEqual(session.next_page(rows).cards, (('movie', 21, 'Sand (21)'),))
            session.change_filter(rows, 401)
            middle = session.next_page(rows)
            end = session.next_page(rows)
            revisited = session.previous_page(rows)
            self.assertEqual(revisited, middle)
            self.assertEqual((end.query, end.page, end.control, end.source), (' sAnD ', 3, 401, 'trakt'))
            self.assertEqual(end.cards, (('movie', 21, 'Sand (21)'), ('show', 21, 'Sand (21)')))
            with self.assertRaisesRegex(PlaylistError, '^stale$'):
                middle.select(rows, 'show', 20)
            restored, index = revisited.select(rows, 'show', 20).return_focus(rows)
            self.assertEqual((restored, index), (middle, 19))
            with self.assertRaises(PlaylistError):
                restored.select(rows, 'movie', 21)
            scan.assert_called_once()
            local.assert_not_called()
        self.assertEqual(restored.back(rows), self.local)
        with self.assertRaises(PlaylistError):
            session.back(rows)
        with self.assertRaises(PlaylistError):
            session.next_page(rows)

    def test_search_tab_and_all_keep_the_same_page_but_restore_the_original_control(self):
        local = search.local_search(self.rows, 103, 'Sand', page=2)
        session = SearchSession(local)
        session.search_trakt(self.rows, self.fixture)
        second = session.next_page(self.rows)
        same = session.change_filter(self.rows, 401)
        self.assertEqual((same.control, same.page, same.cards), (401, 2, second.cards))
        self.assertEqual(session.back(self.rows), local)
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            same.back(self.rows)

    def test_only_visible_labels_formatted_across_one_hundred_pages(self):
        fixture = tuple(Title('show', i, f'Sand {i}') for i in range(1, 2001))
        with patch.object(search, '_plain', wraps=search._plain) as label:
            self.session.search_trakt(self.rows, fixture)
            self.assertEqual(label.call_count, 20)
            for _ in range(99):
                last = self.session.next_page(self.rows)
            self.assertEqual(label.call_count, 2000)
        self.assertEqual((last.page, last.cards[-1]), (100, ('show', 2000, 'Sand 2000')))
        self.assertEqual(self.session.next_page(self.rows), last)

    def test_empty_filter_can_recover_and_back_observes_withdrawal(self):
        session, rows = self.session, self.rows
        empty = session.search_trakt(rows, self.fixture[:1])
        self.assertEqual((empty.source, empty.cards), ('trakt', ()))
        self.assertEqual(session.next_page(rows), empty)
        self.catalogue.revoke(7)
        self.assertEqual(session.change_filter(rows, 401).cards, (('movie', 1, 'Sand (1)'),))
        self.assertEqual(session.back(rows).cards, ())

    def test_local_withdrawal_during_final_probe_does_not_repeat_lookup(self):
        def probes():
            yield self.scope
            self.catalogue.revoke(7)
            yield self.scope

        self.probe.side_effect = probes()
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            result = self.session.search_trakt(self.rows, self.fixture)
            self.assertEqual(len(result.cards), 20)
            scan.assert_called_once()

    def test_cancel_or_close_does_not_start_lookup_or_preserve_history(self):
        with patch.object(search, '_trakt_page') as scan:
            self.assertEqual(self.session.search_trakt(self.rows, None), self.local)
            with self.assertRaises(PlaylistError):
                self.session.search_trakt(self.rows, self.fixture)
            scan.assert_not_called()
        session = SearchSession(self.local)
        session.search_trakt(self.rows, self.fixture)
        self.assertNotIn('sand', repr(session).casefold())
        with self.assertRaises(TypeError):
            copy(session)
        self.probe.reset_mock()
        session.close()
        with self.assertRaises(PlaylistError):
            session.previous_page(self.rows)
        self.probe.assert_not_called()
        self.assertEqual(self.rows.settings(), ())

    def test_hidden_tail_validation_and_one_explicit_action(self):
        for fixture in (self.fixture + self.fixture[-1:], self.fixture + (None,), self.fixture * 50):
            with self.assertRaisesRegex(PlaylistError, '^invalid_fixture$'):
                SearchSession(self.local).search_trakt(self.rows, fixture)
        with self.assertRaises(PlaylistError):
            self.session.next_page(self.rows)
        page = self.session.search_trakt(self.rows, self.fixture)
        with self.assertRaises(PlaylistError):
            SearchSession(page)
        with self.assertRaises(PlaylistError):
            self.session.search_trakt(self.rows, ())
        for control in (True, 103, 402.0, '403'):
            with self.assertRaises(PlaylistError):
                self.session.change_filter(self.rows, control)

    def test_expired_profile_during_boundary_move_discards_page(self):
        self.session.search_trakt(self.rows, self.fixture)
        self.probe.side_effect = [self.scope, ('reader', 3)]
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.session.previous_page(self.rows)
        with self.assertRaises(PlaylistError):
            self.session.back(self.rows)

    def test_refresh_invalidates_filter_even_if_display_matches(self):
        self.session.search_trakt(self.rows, self.fixture)
        self.rows.refresh(PlaylistCatalogue(*self.scope, self.lists, self.probe))
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.session.change_filter(self.rows, 402)

    def test_close_during_probe_cannot_reopen_response(self):
        def cancel():
            self.session.close()
            return self.scope

        self.probe.side_effect = cancel
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.session.search_trakt(self.rows, self.fixture)
        with self.assertRaises(PlaylistError):
            self.session.next_page(self.rows)
