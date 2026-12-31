"""Bound repeated local page moves to the current query and guarded revision."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_performance import _fixtures
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote, SearchView


class BrowseOrderTests(TestCase):
    def open(self, lists=None, query='Title'):
        self.scope = 'viewer', 4
        self.profile = Mock(return_value=self.scope)
        if lists is None:
            lists, _ = _fixtures()
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.profile)
        self.scan = self.enterContext(patch.object(self.catalogue, '_title_matches',
                                                   wraps=self.catalogue._title_matches))
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)
        self.tab = self.remote._typing
        self.remote.edit(401, query)
        return self.remote.flush()

    def test_deep_round_trip_keeps_one_order_but_only_projects_requested_pages(self):
        self.open()
        self.assertIsNone(self.tab._order)
        with patch('tools.skin_unified_search._plain', side_effect=lambda text: text) as label:
            for page in (*range(481, 501), *range(499, 480, -1)):
                view = self.remote.jump(page)
                self.assertEqual((view.page, view.cards[-1][1]), (page, 20 * page))
            self.assertEqual(label.call_count, 39 * 20)
        self.assertEqual(self.scan.call_count, 3)
        self.assertEqual(self.profile.call_count, 80)
        prompt = Mock(return_value=-1)
        self.assertEqual(self.remote.pick_page(prompt), view)
        prompt.assert_called_once()
        self.assertEqual(self.remote.press('select').panel.title, 'Title 9601')
        self.assertEqual(self.remote.press('back'), view)
        self.assertEqual(self.scan.call_count, 3)
        self.assertEqual(self.remote.press('back').state, 'input')
        self.assertIsNone(self.tab._order)

    def test_early_pages_expand_only_after_the_dense_prefix_is_consumed(self):
        self.open()
        self.remote.jump(2)
        self.assertIsNone(self.tab._order)
        for page in (3, 4, 5, 6):
            self.assertEqual(self.remote.jump(page).cards[-1][1], page * 20)
        self.assertEqual(len(self.tab._order.titles), 120)
        self.assertEqual(self.scan.call_count, 3)
        for _ in range(20):
            view = self.remote.press('right')
        self.assertEqual((view.page, view.card, view.cards[0][1]), (7, 0, 121))
        self.assertEqual(len(self.tab._order.titles), 280)
        self.assertEqual(self.scan.call_count, 4)
        self.remote.press('up')
        self.remote.press('right')
        self.assertIsNone(self.tab._order)

    def test_late_alias_keeps_first_position_and_first_matching_title_across_short_tail(self):
        prefix = tuple(Title('movie', n, f'Title {n}') for n in range(1, 41))
        first = Playlist(1, 'Shelf', 'viewer', True, prefix + (
            Title('movie', 88, 'Unmatched'), Title('show', 88, 'Title show')))
        rest = tuple(Title('movie', n, f'Title {n}') for n in range(41, 61))
        later = Playlist(2, 'Other', 'viewer', True, rest + (Title('movie', 88, 'Title alias'),))
        again = Playlist(3, 'Another', 'viewer', True, (Title('movie', 88, 'Title alternate'),))
        self.open([first, later, again])
        self.remote.jump(2)
        for _ in range(3):
            view = self.remote.jump(3)
            self.assertEqual(view.cards[:2], (('movie', 88, 'Title alias'), ('show', 88, 'Title show')))
            self.assertEqual(self.remote.jump(4).cards, (('movie', 59, 'Title 59'), ('movie', 60, 'Title 60')))
        self.assertEqual(self.scan.call_count, 3)
        self.catalogue.revoke(2)
        self.assertEqual(self.remote.jump(3), SearchView('selection_lost'))
        self.assertIsNone(self.tab._order)

    def test_final_probe_can_withdraw_during_reuse(self):
        self.open()
        self.remote.jump(200)
        self.remote.jump(201)
        self.profile.reset_mock()

        def revoke():
            if self.profile.call_count == 2:
                self.catalogue.revoke(1)
            return self.scope

        self.profile.side_effect = revoke
        self.assertEqual(self.remote.jump(202), SearchView('selection_lost'))
        self.assertIsNone(self.tab._order)

    def test_reentrant_edit_during_reuse_cannot_restore_earlier_results(self):
        self.open()
        self.remote.jump(200)
        self.remote.jump(201)

        def edit():
            self.profile.side_effect = None
            self.tab.edit(402, 'Title 88')
            return self.scope

        self.profile.side_effect = edit
        with self.assertRaises(PlaylistError):
            self.tab._probe_local_page(202)
        self.assertIsNone(self.tab._order)
        self.assertEqual(self.tab.flush().cards[0][:2], ('movie', 88))

    def test_explicit_lookup_and_retyping_retire_current_order(self):
        self.open()
        self.remote.jump(100)
        self.remote.jump(101)
        self.remote.press('down')
        self.remote.press('select', fixture=(Title('movie', 8, 'Title fixture'),))
        self.assertIsNone(self.tab._order)
        self.remote.press('back')
        self.remote.press('up')
        self.remote.jump(102)
        self.assertIsNotNone(self.tab._order)
        self.remote.edit(401, 'Title')
        self.assertIsNone(self.tab._order)
        self.assertEqual(self.remote.flush().page, 1)
