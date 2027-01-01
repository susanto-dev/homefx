"""A local Search that had to follow aliases already knows the full order."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class AliasOrderTests(TestCase):
    def open(self, rows):
        self.scope = 'viewer', 4
        self.probe = Mock(return_value=self.scope)
        self.catalogue = PlaylistCatalogue(*self.scope, rows, self.probe)
        remote = SearchRemote(HomeRows(self.catalogue))
        remote.edit(401, 'Night')
        remote.flush()
        remote.jump(2)
        self.assertEqual(remote.jump(3).page, 3)
        self.probe.reset_mock()
        self.scan = self.enterContext(patch.object(self.catalogue, '_title_matches',
                                                   wraps=self.catalogue._title_matches))
        return remote

    def test_filter_and_find_after_full_pass_on_page_three_need_no_more_scans(self):
        rows = [Playlist(i, 'Local', 'viewer', True, tuple(
            Title('movie', n, 'Different' if n == 1 else f'Night {n}')
            for n in range(i * 100 - 99, i * 100 + 1))) for i in range(1, 100)]
        rows.append(Playlist(100, 'Last', 'viewer', True, (Title('movie', 1, 'Night alias'),) + tuple(
            Title('show', n, f'Night show {n}') for n in range(1, 100))))
        remote = self.open(rows)
        for control in (402, 401) * 3:
            view = remote.filter_results(control)
            self.assertEqual(view.cards[view.card][:2], ('movie', 41))
            self.assertEqual(remote.pick_page(lambda *_: -1), view)
        alias = remote.find_title('alias')
        self.assertEqual((alias.page, alias.card, alias.cards[0]), (1, 0, ('movie', 1, 'Night alias')))
        self.scan.assert_not_called()
        self.assertEqual(self.probe.call_count, 52)

    def exact(self):
        items = (Title('movie', 1, 'Other'), Title('show', 1, 'Night show')) + tuple(
            Title('movie', i, f'Night {i}') for i in range(2, 120))
        return self.open([Playlist(1, 'First', 'viewer', True, items),
                          Playlist(2, 'Alias', 'viewer', True, (Title('movie', 1, 'Night first'),)),
                          Playlist(3, 'Later', 'viewer', True, (Title('movie', 1, 'Night alternate'),))])

    def test_exact_prefix_size_keeps_first_matching_alias_and_separate_show(self):
        remote = self.exact()
        view = remote.find_title('first')
        self.assertEqual(view.cards[:2], (('movie', 1, 'Night first'), ('show', 1, 'Night show')))
        self.assertFalse(remote.find_title('alternate').matched)
        self.scan.assert_not_called()

    def test_withdrawal_on_final_probe_prevents_alias_reuse(self):
        remote = self.exact()

        def withdraw():
            if self.probe.call_count == 2:
                self.catalogue.revoke(2)
            return self.scope

        self.probe.side_effect = withdraw
        self.assertEqual(remote.find_title('first'), SearchView('selection_lost'))
        self.assertIsNone(remote._typing._order)
        self.scan.assert_not_called()
