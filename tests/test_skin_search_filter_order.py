"""Reuse one complete local result when changing media filters, never across queries."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchFilterOrderTests(TestCase):
    def open(self, lists):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.scan = self.enterContext(patch.object(self.catalogue, '_title_matches',
                                                   wraps=self.catalogue._title_matches))
        remote = SearchRemote(HomeRows(self.catalogue))
        remote.edit(401, 'Night')
        remote.flush()
        return remote

    def mixed(self, count=2):
        return self.open([Playlist(i, 'Shelf', 'viewer', True, tuple(
            Title(kind, n, f'Night {kind} {n}') for n in range(i * 50 - 49, i * 50 + 1)
            for kind in ('show', 'movie'))) for i in range(1, count + 1)])

    def test_six_switches_and_cancelled_page_pickers_after_find_on_page_500(self):
        remote = self.mixed(100)
        self.assertEqual(remote.find_title('movie 4999').page, 500)
        self.scan.reset_mock()
        self.probe.reset_mock()
        prompt = Mock(return_value=-1)
        for control in (402, 401) * 3:
            view = remote.filter_results(control)
            self.assertEqual(view.cards[view.card][:2], ('movie', 4999))
            self.assertEqual((view.page, view.card), (250, 18) if control == 402 else (500, 17))
            self.assertEqual(remote.pick_page(prompt), view)
        self.assertEqual((prompt.call_count, self.probe.call_count), (6, 48))
        self.scan.assert_not_called()

    def test_late_alias_and_same_number_show_keep_independent_order_across_pages(self):
        items = (Title('movie', 7, 'Other'), Title('show', 7, 'Night show'))
        rest = tuple(Title('movie', i, f'Night {i}') for i in range(10, 51))
        remote = self.open([Playlist(1, 'One', 'viewer', True, items + rest),
                            Playlist(2, 'Two', 'viewer', True, (Title('movie', 7, 'Night alias'),))])
        remote.find_title('alias')
        self.scan.reset_mock()
        self.assertEqual(remote.filter_results(402).cards[0], ('movie', 7, 'Night alias'))
        self.assertEqual(remote.jump(3).cards[0][1], 49)
        excluded = remote.filter_results(403)
        self.assertEqual((excluded.state, excluded.card), ('filter', None))
        self.assertEqual(remote.press('down').cards, (('show', 7, 'Night show'),))
        restored = remote.filter_results(401)
        self.assertEqual(restored.card, 1)
        self.assertEqual(restored.cards[:2], (('movie', 7, 'Night alias'), ('show', 7, 'Night show')))
        self.scan.assert_not_called()

    def test_incomplete_prefix_never_claims_to_include_late_results(self):
        remote = self.mixed()
        remote.jump(2)
        remote.jump(3)
        self.assertFalse(remote._typing._order.complete)
        self.scan.reset_mock()
        remote.filter_results(403)
        self.assertEqual(self.scan.call_count, 1)
        self.assertEqual(remote.jump(5).cards[-1][:2], ('show', 100))

    def test_withdrawal_during_reuse_clears_find_and_the_retained_order(self):
        remote = self.mixed()
        remote.find_title('movie 99')
        remote.filter_results(402)
        self.probe.reset_mock()

        def withdraw():
            if self.probe.call_count == 2:
                self.catalogue.revoke(1)
            return self.scope

        self.probe.side_effect = withdraw
        self.assertEqual(remote.filter_results(401), SearchView('selection_lost'))
        self.assertIsNone(remote._typing._all_order)
        self.assertEqual(remote.flush(), SearchView('input'))

    def test_cancelled_keyboard_session_cannot_supply_an_excluded_title_filter(self):
        remote = self.mixed()
        remote.find_title('movie 99')
        remote._typing.cancel()
        self.assertEqual(remote.filter_results(403), SearchView('selection_lost'))
        self.assertEqual(remote.flush(), SearchView('input'))

    def test_retyping_and_explicit_lookup_discard_the_mixed_order(self):
        remote = self.mixed()
        remote.find_title('movie 99')
        remote.filter_results(402)
        remote.edit(401, 'Night show 10')
        self.assertIsNone(remote._typing._all_order)
        self.assertEqual(remote.flush().cards, (('show', 10, 'Night show 10'), ('show', 100, 'Night show 100')))
        remote.edit(401, 'Night')
        remote.flush()
        remote.find_title('movie 99')
        remote.filter_results(402)
        remote.press('down')
        remote.press('select', fixture=(Title('movie', 7, 'Night'),))
        self.assertIsNone(remote._typing._all_order)
        self.assertEqual(remote.filter_results(401).cards, (('movie', 7, 'Night'),))
