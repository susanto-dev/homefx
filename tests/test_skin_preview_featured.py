"""Decorate only an explicitly focused matching-list title in local Search."""
from copy import copy
from dataclasses import replace
import gc
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from weakref import ref

from tools.skin_artwork import Artwork
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class PreviewFeaturedTests(TestCase):
    def setUp(self):
        self.profile = Mock(return_value=('viewer', 4))
        items = tuple(Title('movie', n, f'Film {n}') for n in range(1, 22))
        tail = (Title('show', 21, 'Night [A]$'), Title('movie', 22, 'Night B'))
        listing = Playlist(3, 'Favourites', 'viewer', True, items + tail)
        alias = Playlist(4, 'Other', 'viewer', True, (Title('show', 21, 'Other title'),))
        self.catalogue = PlaylistCatalogue('viewer', 4, [listing, alias], self.profile)
        self.editor = SavedHome(self.enterContext(TemporaryDirectory()), self.catalogue)
        self.tabs = SkinTabs(self.editor)
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        self.search = self.tabs.active
        self.search.edit(401, 'Favourites')
        self.card = self.search.flush()
        self.header = self.search.matching_lists()
        self.first = self.tabs.press('select')
        self.read = Mock(side_effect=lambda kind, key: key if kind == 'movie' else 77)
        self.cancelled = Mock(return_value=False)

    def queue(self, view):
        return self.tabs.queue_artwork(view, first=0, count=5)

    def deliver(self, ticket, read=None):
        return self.tabs.flush_artwork(ticket, read=read, cancelled=self.cancelled, featured=True)

    def test_last_find_wins_and_only_visible_strip_uses_swatches_without_a_page_read(self):
        old = self.search.find_title('Film 1')
        first = self.queue(old)
        view = self.search.find_title('Night')
        self.assertEqual((view.page, view.focus), (2, 1))
        self.profile.reset_mock()
        with (patch.object(self.catalogue, 'preview') as preview,
              patch.object(self.catalogue, 'search_titles') as search,
              patch.object(self.catalogue, '_preview_match') as match):
            last = self.queue(view)
            self.assertEqual(self.deliver(first, self.read), Artwork('stale'))
            self.profile.assert_not_called()
            self.read.assert_not_called()
            image = self.deliver(last, self.read)
            self.assertEqual(self.deliver(last), Artwork('stale'))
            preview.assert_not_called()
            search.assert_not_called()
            match.assert_not_called()
        self.assertEqual(self.profile.call_count, 16)
        self.assertEqual([call.args for call in self.read.call_args_list],
                         [('show', 21), ('movie', 21), ('movie', 22)])
        self.assertEqual(image.row.featured, ('Night (A)＄', 'Series', 77))
        self.assertEqual(image.slots, (21, 77, 22))
        self.assertEqual(self.tabs.press('select').panel.actions, ('Choose episode',))
        self.assertEqual(self.tabs.press('back'), view)
        self.assertEqual(self.editor.rows.settings(), ())

    def test_return_from_explicit_choice_needs_no_find_and_text_uses_private_card(self):
        self.assertEqual(self.search.pick_title(Mock(side_effect=[1, 9])).panel.title, 'Film 20')
        view = self.tabs.press('back')
        self.assertEqual((view.focus, view.matched), (19, None))
        object.__setattr__(view.preview, 'cards', (('show', 12, 'Substitute'),))
        object.__setattr__(view, 'focus', 0)
        self.profile.reset_mock()
        with patch.object(self.catalogue, 'preview') as preview:
            ticket = self.tabs.queue_artwork(view, first=19, count=1)
            image = self.deliver(ticket)
            preview.assert_not_called()
        self.assertEqual(self.profile.call_count, 4)
        self.assertEqual(image.row.posters, (('Film 20', 'Movie', None),))
        self.assertNotIn('Film', repr(image.row))
        with self.assertRaises(TypeError):
            copy(image.row)
        self.assertEqual(self.tabs.press('back'), self.header)
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_unfocused_missed_copied_and_hidden_preview_cannot_decorate(self):
        self.assertIsNone(self.queue(self.first))
        focused = self.search.find_title('Night')
        self.assertIsNone(self.queue(replace(focused)))
        old = self.queue(focused)
        miss = self.search.find_title('No match')
        self.assertEqual(miss.focus, 1)
        self.assertIsNone(self.queue(miss))
        self.assertEqual(self.deliver(old, self.read), Artwork('stale'))
        hit = self.search.find_title('Night')
        old = self.queue(hit)
        self.search.press('select')
        self.assertEqual(self.deliver(old, self.read), Artwork('stale'))
        self.assertIsNone(self.queue(hit))
        current = self.tabs.press('back')
        self.assertIsNone(self.queue(hit))
        self.assertEqual(self.tabs.artwork(current, first=2, count=1, read=self.read,
                                           cancelled=self.cancelled), Artwork('stale'))
        self.read.assert_not_called()

    def test_cancellation_then_withdrawal_drops_all_posters_even_if_alias_survives(self):
        hit = self.search.find_title('Night')
        self.cancelled.side_effect = [False, True]
        self.assertEqual(self.deliver(self.queue(hit), self.read), Artwork('cancelled'))
        self.read.assert_called_once_with('show', 21)
        nested = []

        def withdraw():
            nested.extend((self.tabs.press('back').state, self.search.find_title('Film').state))
            self.catalogue.revoke(3)
            return False

        self.cancelled.side_effect = withdraw
        self.assertEqual(self.deliver(self.queue(hit)), Artwork('stale'))
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual(self.tabs.press('select').state, 'selection_lost')

    def test_profile_change_in_first_swatch_prevents_neighbours_and_caption(self):
        hit = self.search.find_title('Night')

        def switch(kind, key):
            self.profile.return_value = 'other', 5
            return key

        self.read.side_effect = switch
        self.assertEqual(self.deliver(self.queue(hit), self.read), Artwork('stale'))
        self.read.assert_called_once_with('show', 21)
        self.assertEqual(self.tabs.press('select').state, 'selection_lost')
        self.assertIsNone(self.queue(hit))

    def test_keyboard_edit_releases_pending_display_without_access_or_artwork_reads(self):
        view = self.search.find_title('Night')
        ticket = self.queue(view)
        weak = ref(view)
        del view
        self.profile.reset_mock()
        self.assertTrue(self.search.edit(401, 'Other'))
        gc.collect()
        self.assertIsNone(weak())
        self.assertEqual(self.deliver(ticket, self.read), Artwork('stale'))
        self.profile.assert_not_called()
        self.read.assert_not_called()
