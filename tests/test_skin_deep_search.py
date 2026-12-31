"""Page boundaries across mixed media, duplicate names and withdrawn lists."""
from unittest import TestCase
from unittest.mock import Mock

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title


class DeepSearchTests(TestCase):
    def test_late_alias_at_start_of_deep_page_and_withdrawal_during_read(self):
        scope = ('reader', 1)
        current = Mock(return_value=scope)
        titles = tuple(Title(kind, key, 'Match') for key in range(1, 5001)
                       for kind in ('movie', 'show'))
        lists = [Playlist(i + 1, 'Row', 'reader', True, titles[i * 100:i * 100 + 100])
                 for i in range(98)]
        alias = Title('movie', 4941, 'Alternative')
        match = Title('movie', 4941, 'Match later')
        lists.append(Playlist(99, 'Row', 'reader', True, (*titles[9800:9880], alias, *titles[9881:9900])))
        lists.append(Playlist(100, 'Shared', 'writer', False,
                              (titles[9879], *titles[9900:9997], titles[9899], match)))
        catalogue = PlaylistCatalogue(*scope, lists, current)
        row, shared = catalogue.find()[-2:]
        page = catalogue.search_titles('match', page=495)
        self.assertEqual(page[0], (match, (row, shared)))
        self.assertEqual(page[1:-1], tuple((title, (row,)) for title in titles[9881:9899]))
        self.assertEqual(page[-1], (titles[9899], (row, shared)))
        self.assertEqual(catalogue.search_titles('match', page=500),
                         tuple((title, (shared,)) for title in titles[9980:9997]))

        def withdraw():
            if current.call_count == 2:
                catalogue.revoke(100)
            return scope

        current.reset_mock()
        current.side_effect = withdraw
        self.assertEqual(catalogue.search_titles('match', page=495),
                         tuple((title, (row,)) for title in titles[9881:9900]))
        self.assertEqual(current.call_count, 2)
