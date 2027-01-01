"""Keep the verified local Search order when returning from playlist matches."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote, SearchView


class ListReturnOrderTests(TestCase):
    def open(self, lists):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        self.source = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.rows = HomeRows(self.source)
        self.remote = SearchRemote(self.rows)
        self.remote.edit(401, 'Night')
        self.remote.flush()

    def test_repeat_find_on_page_500_after_list_previews_keeps_all_profile_checks(self):
        self.open([Playlist(i, f'Night Shelf {i}', 'viewer', True, tuple(
            Title(kind, n, f'Night {kind} {n}') for n in range(i * 50 - 49, i * 50 + 1)
            for kind in ('show', 'movie'))) for i in range(1, 101)])
        remote = self.remote
        found = remote.find_title('movie 4999')
        self.assertEqual((found.page, found.card), (500, 17))
        self.probe.reset_mock()
        with patch.object(self.source, '_title_matches', wraps=self.source._title_matches) as scan:
            for _ in range(6):
                header = remote.matching_lists()
                self.assertEqual(remote.press('select').state, 'preview')
                self.assertEqual(remote.press('back'), header)
                restored = remote.press('back')
                self.assertEqual((restored.page, restored.card), (500, 17))
                self.assertEqual(remote.find_title('movie 4999'), found)
            self.assertEqual(self.probe.call_count, 72)
            scan.assert_not_called()

    def open_alias(self):
        first = tuple(Title('movie', n, f'Night movie {n}') for n in range(1, 22))
        self.open([Playlist(1, 'Night', 'viewer', True, first + (Title('show', 21, 'Other'),)),
                   Playlist(2, 'Alias', 'viewer', True, (Title('show', 21, 'Night alias'),))])
        self.remote.find_title('movie 1')
        self.remote.filter_results(402)
        self.old_page = self.remote._page
        self.assertEqual(self.remote.matching_lists().state, 'list')

    def test_filtered_return_reuses_late_alias_but_retires_previously_displayed_page(self):
        self.open_alias()
        with patch.object(self.source, '_title_matches', wraps=self.source._title_matches) as scan:
            self.remote.press('back')
            with self.assertRaises(PlaylistError):
                self.old_page.select(self.rows, 'movie', 1)
            self.remote.filter_results(401)
            found = self.remote.find_title('alias')
            self.assertEqual((found.page, found.card), (2, 1))
            self.assertEqual(found.cards[found.card], ('show', 21, 'Night alias'))
            scan.assert_not_called()

    def test_withdrawal_during_return_drops_mixed_order_even_with_unchanged_movie_page(self):
        self.open_alias()
        self.probe.reset_mock()

        def withdraw():
            if self.probe.call_count == 2:
                self.source.revoke(2)
            return self.scope

        self.probe.side_effect = withdraw
        self.assertEqual(self.remote.press('back').cards, self.old_page.cards)
        self.remote.filter_results(401)
        self.assertFalse(self.remote.find_title('alias').matched)
        self.assertEqual(self.remote.jump(2).cards, (('movie', 21, 'Night movie 21'),))

    def test_cancelled_typing_session_cannot_regain_an_order_during_return(self):
        self.open_alias()
        self.probe.side_effect = lambda: self.remote._typing.cancel() or self.scope
        self.assertEqual(self.remote.press('back'), SearchView('selection_lost'))
        self.assertEqual(self.remote.flush(), SearchView('input'))
