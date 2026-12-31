"""Jump inside a list preview and return to the exact local Search card."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchListPageTests(TestCase):
    def setUp(self):
        owner = 'viewer', 2
        entries = tuple(Title('movie', i, f'Night {i}') for i in range(1, 1984))
        shelf = Playlist(8, 'Night', 'viewer', True, entries)
        self.catalogue = PlaylistCatalogue(*owner, [shelf], lambda: owner)
        self.rows = HomeRows(self.catalogue)
        self.search = SearchRemote(self.rows)
        self.search.edit(402, 'Night')
        self.search.flush()
        self.search.jump(3)
        self.card = self.search.press('right')
        self.header = self.search.matching_lists()
        self.assertEqual(self.header.state, 'list')

    def test_last_page_reads_one_preview_then_returns_to_local_card(self):
        invalid = Mock()
        self.assertEqual(self.search.pick_page(invalid), SearchView('invalid'))
        invalid.assert_not_called()
        self.search.press('select')
        choose = Mock(side_effect=[9, 9])
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            last = self.search.pick_page(choose)
            self.assertEqual((last.page, len(last.preview.cards)), (100, 3))
            self.assertEqual(last.preview.cards[-1][:2], ('movie', 1983))
            read.assert_called_once_with(8, 'movie', page=100)
        self.assertEqual(self.search.press('back'), self.header)
        self.assertEqual(self.search.press('back'), self.card)
        self.assertEqual(self.rows.settings(), ())

    def test_cancel_on_second_dialog_preserves_preview_and_rejects_nested_input(self):
        original = self.search.press('select')

        nested = []

        def prompt(labels, focus):
            nested.append(self.search.press('back'))
            return 9 if labels[0].startswith('Pages') else None

        self.assertEqual(self.search.pick_page(prompt), original)
        self.assertEqual(nested, [SearchView('busy')] * 2)
        self.assertEqual(self.search.press('back'), self.header)

    def test_revoked_preview_clears_both_search_and_list_on_cancel(self):
        self.search.press('select')

        def revoke(labels, focus):
            self.catalogue.revoke(8)
            return None

        self.assertEqual(self.search.pick_page(revoke), SearchView('selection_lost'))
        self.assertEqual(self.search.flush(), SearchView('input'))
