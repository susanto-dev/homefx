"""Bound visible Home work and discard private labels across interrupted reads."""
from unittest import TestCase
from unittest.mock import patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import home_window


class WindowTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        items = tuple(Title('show' if i % 2 else 'movie', i + 1, f'Title [B]{i}') for i in range(100))
        self.lists = [Playlist(i, f'Row {i}', 'viewer', True, items) for i in range(1, 101)]
        self.catalogue = self.snapshot()
        self.rows = HomeRows(self.catalogue)
        for row in self.lists:
            self.rows.pin(row.id)

    def snapshot(self):
        return PlaylistCatalogue('viewer', 1, self.lists, lambda: self.scope)

    def test_full_catalogue_only_opens_visible_pages_and_continues_by_id(self):
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            window = home_window(self.rows, 203)
            self.assertEqual([call.args[0] for call in read.call_args_list], [1, 2])
            self.assertEqual([len(row.cards) for row in window.rows], [20, 20])
            for row in window.rows:
                self.assertTrue(all(kind == 'show' and '[' not in label for kind, _, label in row.cards))
            self.rows.move(3, 99)
            last = home_window(self.rows, 203, first=window.next_id)
            self.assertEqual([row.list_id for row in last.rows], [3])
            self.assertIsNone(last.next_id)
            self.assertEqual(read.call_count, 3)

    def test_lost_anchor_and_invalid_window_never_open_neighbours(self):
        self.rows.hide(1)
        with patch.object(self.catalogue, 'preview') as read:
            self.assertEqual(home_window(self.rows, 101, first=1).state, 'selection_lost')
            for count in (True, 0, 5):
                self.assertEqual(home_window(self.rows, 101, count=count).state, 'invalid')
            read.assert_not_called()

    def test_pending_window_discards_earlier_rows_when_access_changes(self):
        original = self.rows.open_row

        def read(key, kind):
            items = original(key, kind)
            if key == 2:
                self.catalogue.revoke(1)
            return items

        with patch.object(self.rows, 'open_row', side_effect=read):
            window = home_window(self.rows, 201)
        self.assertEqual((window.state, window.rows, window.next_id), ('unavailable', (), None))

    def test_same_headers_after_refresh_cannot_mix_card_snapshots(self):
        original = self.rows.open_row

        def refresh(key, kind):
            items = original(key, kind)
            self.rows.refresh(self.snapshot())
            return items

        with patch.object(self.rows, 'open_row', side_effect=refresh):
            window = home_window(self.rows, 201)
        self.assertEqual((window.state, window.rows), ('unavailable', ()))
