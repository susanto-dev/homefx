"""Request synthetic Home swatches from an active display only."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_artwork import Artwork
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote, RemoteView


class HomeArtworkTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        lists = [Playlist(key, f'Row {key}', 'viewer', True,
                          tuple(Title(kind, i, f'Title {i}') for i in range(1, 24)))
                 for key, kind in enumerate(('movie', 'show', 'movie'), 1)]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        for row in lists:
            self.rows.pin(row.id)
        self.rows.hide(3)
        self.remote = HomeRemote(self.rows)
        self.read = Mock(side_effect=lambda kind, key: key)
        self.cancelled = Mock(return_value=False)

    def request(self, view):
        return self.remote.artwork(view, read=self.read, cancelled=self.cancelled)

    def test_only_focused_row_and_page_are_read_without_new_previews(self):
        with patch('tools.skin_remote.artwork', side_effect=AssertionError):
            self.remote.press('down')
            self.remote.press('down')
            view = self.remote.press('right')
        # Changing display data cannot redirect a request to another row or title.
        object.__setattr__(view, 'row', 0)
        object.__setattr__(view.window.rows[1], 'cards', (('movie', 99, 'Other'),))
        with patch.object(self.catalogue, 'preview') as preview:
            self.assertEqual(self.request(view), Artwork('ready', tuple(range(1, 21))))
            preview.assert_not_called()
        calls = [call.args for call in self.read.call_args_list]
        self.assertEqual(calls[0], ('show', 2))
        self.assertCountEqual(calls, [('show', key) for key in range(1, 21)])
        for _ in range(19):
            view = self.remote.press('right')
        self.read.reset_mock()
        self.assertEqual(self.request(view), Artwork('ready', (21, 22, 23)))
        self.assertEqual(self.read.call_count, 3)
        self.assertEqual(self.remote.press('select').panel.title, 'Title 21')

    def test_only_latest_card_view_can_request_work(self):
        first = self.remote.press('down')
        latest = self.remote.press('left')
        self.assertEqual(first, latest)
        for view in (None, first, replace(latest), HomeRemote(self.rows).press('down')):
            self.assertEqual(self.request(view), Artwork('stale'))
        panel = self.remote.press('select')
        self.assertEqual(self.request(latest), Artwork('stale'))
        self.assertEqual(self.request(panel), Artwork('stale'))
        restored = self.remote.press('back')
        self.rows.hide(2)
        self.assertEqual(self.request(restored), Artwork('stale'))
        self.assertTrue(self.remote.close())
        self.assertEqual(self.request(restored), Artwork('closed'))
        self.read.assert_not_called()
        self.cancelled.assert_not_called()

    def test_nested_input_is_busy_and_cancellation_leaves_focus_usable(self):
        view = self.remote.press('down')
        nested = []

        def read(kind, key):
            nested.extend([self.request(view), self.remote.press('back'), self.remote.close()])
            self.cancelled.return_value = True
            return 1

        self.read.side_effect = read
        self.assertEqual(self.request(view), Artwork('cancelled'))
        self.assertEqual(nested, [Artwork('busy'), RemoteView('busy'), False])
        self.read.assert_called_once_with('movie', 1)
        self.assertEqual(self.remote.press('right').card, 1)
        self.assertFalse(self.rows._dialog_lock.locked())

    def test_profile_change_on_last_read_discards_all_swatches(self):
        view = self.remote.press('down')

        def read(kind, key):
            if key == 20:
                self.scope = ('viewer', 2)
            return key

        self.read.side_effect = read
        self.assertEqual(self.request(view), Artwork('stale'))
        self.assertEqual(self.read.call_count, 20)
        self.scope = ('viewer', 1)
        self.assertEqual(self.request(view), Artwork('stale'))
        self.assertEqual(self.read.call_count, 20)
        self.assertEqual(self.remote.press('right'), RemoteView('selection_lost'))

    def test_withdrawal_from_cancellation_probe_prevents_read(self):
        view = self.remote.press('down')
        self.cancelled.side_effect = lambda: self.catalogue.revoke(3) or False
        self.assertEqual(self.request(view), Artwork('stale'))
        self.read.assert_not_called()
