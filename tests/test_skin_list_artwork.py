"""Optional swatches for one settled My List preview, using synthetic data only."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch

from tools.skin_artwork import Artwork
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class ListArtworkTests(TestCase):
    def setUp(self):
        self.profile = Mock(return_value=('viewer', 4))
        movies = tuple(Title('movie', n, f'Film {n}') for n in range(1, 22))
        series = Title('show', 21, '[Night]')
        private = Playlist(1, 'Saved', 'viewer', True, (*movies, series, Title('movie', 22, 'Film 22')))
        public = Playlist(2, '[Public]', 'guest', False, (movies[-1], series))
        self.catalogue = PlaylistCatalogue('viewer', 4, [private, public], self.profile)
        self.editor = SavedHome(self.enterContext(TemporaryDirectory()), self.catalogue)
        self.tabs = SkinTabs(self.editor)
        self.press = self.tabs.press
        self.read = Mock(side_effect=lambda kind, key: key if kind == 'movie' else 77)
        self.cancelled = Mock(return_value=False)

    def open_private(self, limit=20):
        self.press('left')
        self.press('down')
        self.assertTrue(self.tabs.set_artwork_limit(limit))
        for key in ('back', 'right', 'right', 'down', 'left', 'down'):
            header = self.press(key)
        self.assertIsNone(self.queue(header))
        self.assertIsNone(self.queue(self.press('select')))
        return self.tabs.active

    def queue(self, view):
        return self.tabs.queue_artwork(view, first=0, count=5)

    def deliver(self, ticket):
        return self.tabs.flush_artwork(ticket, read=self.read, cancelled=self.cancelled, featured=True)

    def test_latest_find_spends_display_limit_focus_first_without_reopening_preview(self):
        remote = self.open_private(limit=2)
        old = self.queue(remote.find_title('Film 1'))
        hit = remote.find_title('Night')
        self.assertEqual((hit.page, hit.focus), (2, 1))
        self.profile.reset_mock()
        with (patch.object(self.catalogue, 'preview') as preview,
              patch.object(self.catalogue, '_preview_match') as find):
            last = self.queue(hit)
            self.assertEqual(self.deliver(old), Artwork('stale'))
            self.read.assert_not_called()
            self.profile.assert_not_called()
            result = self.deliver(last)
            self.assertEqual(self.deliver(last), Artwork('stale'))
            preview.assert_not_called()
            find.assert_not_called()
        self.assertEqual(self.read.call_args_list, [call('show', 21), call('movie', 21)])
        self.assertEqual(self.profile.call_count, 12)
        self.assertEqual(result.slots, (21, 77, None))
        self.assertEqual(result.row.featured, ('(Night)', 'Series', 77))
        self.assertEqual(len(result.row.posters), 3)
        self.assertEqual(self.editor.rows.settings(), ())
        self.assertEqual(remote.pin(hit.preview).state, 'pinned')
        self.assertIsNone(self.queue(hit))

    def test_picker_in_caption_mode_uses_only_the_visible_window_and_private_focus(self):
        self.open_private(limit=0)
        view = self.press('title', prompt=Mock(side_effect=[1, 8]))
        object.__setattr__(view.preview, 'cards', (('show', 6, 'Substitute'),))
        object.__setattr__(view, 'focus', 0)
        self.profile.reset_mock()
        result = self.tabs.artwork(view, first=17, count=3, read=self.read, cancelled=self.cancelled, featured=True)
        self.assertEqual((result.row.focus, result.row.featured), (1, ('Film 19', 'Movie', None)))
        self.assertEqual(len(result.row.posters), 3)
        self.assertEqual(self.profile.call_count, 4)
        self.read.assert_not_called()

    def test_public_reference_uses_plain_header_and_original_targets(self):
        for key in ('right', 'down', 'left', 'left'):
            self.press(key)
        remote = self.tabs.active
        remote.open_reference('https://trakt.tv/users/guest/lists/2')
        hit = self.press('title', prompt=lambda *_: 1)
        self.assertEqual(hit.preview.header, '(Public) · guest · Public')
        object.__setattr__(hit.preview, 'cards', (('show', 6, 'Substitute'),))
        result = self.deliver(self.queue(hit))
        self.assertEqual(result.row.featured, ('(Night)', 'Series', 77))
        self.assertEqual(self.read.call_args_list, [call('show', 21), call('movie', 21)])
        self.assertEqual(self.press('back').state, 'filter')
        self.assertEqual(self.editor.rows.settings(), ())

    def test_copies_misses_and_leaving_the_page_retire_the_strip(self):
        remote = self.open_private()
        hit = remote.find_title('Night')
        self.assertIsNone(self.queue(replace(hit)))
        ticket = self.queue(hit)
        miss = remote.find_title('Missing')
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.assertIsNone(self.queue(miss))
        ticket = self.queue(remote.find_title('Night'))
        self.press('left')
        self.assertEqual(self.deliver(ticket), Artwork('stale'))
        self.cancelled.assert_not_called()
        self.read.assert_not_called()

    def test_cancel_retry_and_withdrawal_discard_partial_strips_even_with_public_alias(self):
        remote = self.open_private()
        hit = remote.find_title('Night')
        self.cancelled.side_effect = [False, True]
        self.assertEqual(self.deliver(self.queue(hit)), Artwork('cancelled'))
        self.read.assert_called_once_with('show', 21)
        self.cancelled.side_effect = None
        nested = []

        def withdraw(*args):
            nested.extend((self.press('back').state, remote.find_title('Film').state, remote.close()))
            self.catalogue.revoke(1)
            return 42

        self.read.side_effect = withdraw
        self.assertEqual(self.deliver(self.queue(hit)), Artwork('stale'))
        self.assertEqual(nested, ['busy', 'busy', False])
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(self.press('right').state, 'selection_lost')

    def test_shared_dialog_lock_blocks_nested_search_and_releases_after_cancel(self):
        hit = self.open_private().find_title('Night')
        other = SkinTabs(self.editor)
        for key in ('right', 'right', 'down'):
            other.press(key)
        other.active.edit(401, 'Night')
        view = other.active.flush()
        nested = []

        def decorate():
            return other.artwork(view, first=0, count=1, read=self.read, cancelled=lambda: False)

        self.cancelled.side_effect = lambda: nested.append(decorate()) or True
        self.assertEqual(self.deliver(self.queue(hit)), Artwork('cancelled'))
        self.assertEqual(nested, [Artwork('busy')])
        self.read.assert_not_called()
        self.assertEqual(decorate(), Artwork('ready', (77,)))

    def test_revision_change_during_cancellation_probe_prevents_reader(self):
        hit = self.open_private().find_title('Night')
        self.cancelled.side_effect = lambda: self.editor.rows.pin(2) or False
        self.assertEqual(self.deliver(self.queue(hit)), Artwork('stale'))
        self.read.assert_not_called()
