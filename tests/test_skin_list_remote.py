"""Exercise My List keys without Kodi, a live account or any source reader."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


class ListRemoteTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 1))
        self.movie = Title('movie', 1, '[B]$INFO[test]')
        self.series = Title('show', 1, 'Cove')
        self.lists = (
            Playlist(1, 'Stories', 'guest', False, (self.movie, self.series)),
            Playlist(2, 'Stories', 'viewer', False, (self.movie,)),
            Playlist(3, '[B]$INFO[secret]', 'viewer', True, (self.series,)),
            Playlist(4, 'Outside', 'guest', True, (self.movie,)),
        )
        self.open_lists(self.lists)

    def open_lists(self, lists):
        self.catalogue = PlaylistCatalogue('viewer', 1, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = ListRemote(self.rows)

    def keys(self, *keys):
        for key in keys:
            result = self.remote.press(key)
        return result

    def test_tab_and_filter_controls_do_not_open_headers(self):
        self.assertEqual(self.keys('down', 'left', 'left'), ListView('filter', 304))
        self.assertEqual(self.keys('right', 'right', 'up'), ListView('tab'))
        self.assertEqual(self.keys('right'), ListView('tab', 103))
        self.assertEqual(self.keys('down').state, 'closed')
        self.assertEqual(ListRemote(self.rows).press('left'), ListView('tab', 101))
        self.probe.assert_not_called()

    def test_public_ownership_is_distinct_from_visibility_and_pinning(self):
        headers = self.keys('down', 'left', 'left', 'down')
        self.assertEqual(headers.labels, ('Stories · guest · Public', 'Stories · viewer · Public · Yours'))
        other = self.keys('select').preview
        self.assertFalse(other.owned)
        self.assertEqual(other.header, 'Stories · guest · Public')
        self.assertEqual(other.cards[0], ('movie', 1, '(B)＄INFO(test)'))
        self.assertEqual(self.keys('back'), headers)
        own = self.keys('down', 'select').preview
        self.assertTrue(own.owned)
        self.assertEqual(self.remote.pin(other).state, 'invalid')
        self.assertEqual(self.rows.settings(), ())
        self.assertEqual(self.remote.pin(own).state, 'pinned')
        self.assertEqual(self.remote.pin(own).state, 'invalid')
        self.assertEqual(self.keys('back').focus, 1)
        self.assertEqual([row.id for row in self.rows.home()], [2])
        self.assertEqual(self.keys('back', 'back'), ListView('tab'))

    def test_private_headers_are_guarded_and_labels_are_plain(self):
        private = self.keys('down', 'left', 'down')
        self.assertEqual(private.labels, ('(B)＄INFO(secret) · viewer · Private · Yours',))
        with self.assertRaises(TypeError):
            copy(private)
        self.probe.return_value = ('viewer', 2)
        self.assertEqual(self.keys('select'), ListView('selection_lost', 305))
        self.assertEqual(self.keys('up'), ListView('tab'))

    def test_filters_apply_to_headers_and_cards_before_paging(self):
        shows = tuple(Title('show', i, f'Cove {i}') for i in range(1, 22))
        self.open_lists((Playlist(1, 'Mixed', 'guest', False, (self.movie, *shows)), self.lists[1]))
        movies = self.keys('down', 'right', 'down', 'select')
        self.assertEqual(movies.preview.cards, (('movie', 1, '(B)＄INFO(test)'),))
        series = self.keys('back', 'back', 'right', 'down')
        self.assertEqual((series.control, series.labels), (303, ('Mixed · guest · Public',)))
        first = self.keys('select')
        self.assertEqual(len(first.preview.cards), 20)
        second = self.keys('right')
        self.assertEqual((second.page, second.preview.cards), (2, (('show', 21, 'Cove 21'),)))
        self.assertEqual(self.keys('right'), second)
        self.assertEqual(self.keys('left'), first)
        self.assertEqual(self.remote.pin(first.preview).state, 'invalid')
        self.assertEqual(self.keys('back'), series)
        self.assertEqual(self.keys('up'), ListView('filter', 303))

    def test_empty_header_section_and_empty_list_are_different(self):
        self.open_lists((Playlist(1, 'New', 'viewer', False, ()),))
        self.assertEqual(self.keys('down', 'left', 'down'), ListView('empty', 305))
        empty = self.keys('right', 'down', 'select')
        self.assertEqual(empty.preview.cards, ())
        self.assertEqual(empty.preview.header, 'New · viewer · Public')
        self.assertEqual(self.remote.pin(empty.preview).state, 'pinned')
        self.assertEqual([row.id for row, visible in self.rows.settings() if visible], [1])

    def test_return_uses_id_even_when_a_previous_header_vanishes(self):
        self.keys('down', 'down', 'down', 'select')
        self.catalogue.revoke(1)
        restored = self.keys('back')
        self.assertEqual((restored.focus, restored.labels[0]), (0, 'Stories · viewer · Public · Yours'))
        self.keys('select')
        self.catalogue.revoke(2)
        self.assertEqual(self.keys('back'), ListView('selection_lost', 301))

    def test_withdrawal_during_final_preview_probe_discards_every_label(self):
        self.keys('down', 'down')
        self.probe.reset_mock()

        def revoke():
            if self.probe.call_count == 4:
                self.catalogue.revoke(1)
            return ('viewer', 1)

        self.probe.side_effect = revoke
        self.assertEqual(self.keys('select'), ListView('selection_lost', 301))
        self.assertEqual(self.rows.settings(), ())

    def test_refresh_cannot_replace_a_creator_under_an_existing_preview(self):
        preview = self.keys('down', 'down', 'select').preview
        replacement = Playlist(1, 'Stories', 'new', False, (self.movie, self.series))
        self.rows.refresh(PlaylistCatalogue('viewer', 1, (replacement,), self.probe))
        self.assertEqual(self.remote.pin(preview), ListView('selection_lost', 301))
        self.assertEqual(self.rows.settings(), ())

    def test_withdrawal_at_pin_lookup_cannot_stage_a_neighbour(self):
        preview = self.keys('down', 'down', 'select').preview
        with self.assertRaises(TypeError):
            copy(preview)

        def withdraw(query=''):
            self.catalogue.revoke(1)
            return PlaylistCatalogue.find(self.catalogue, query)

        with patch.object(self.catalogue, 'find', side_effect=withdraw):
            self.assertEqual(self.remote.pin(preview), ListView('selection_lost', 301))
        self.assertEqual(self.rows.settings(), ())

    def test_nested_navigation_cannot_redirect_an_explicit_pin(self):
        preview = self.keys('down', 'down', 'select').preview
        replies = []

        def nested():
            replies.append((self.remote.pending, self.keys('back').state,
                            self.remote.pin(preview).state, self.remote.close()))
            return ('viewer', 1)

        self.probe.side_effect = nested
        result = self.remote.pin(preview)
        self.probe.side_effect = None
        self.assertEqual(result.state, 'pinned')
        self.assertEqual(set(replies), {(True, 'busy', 'busy', False)})
        self.assertEqual([row.id for row in self.rows.home()], [1])

    def test_display_cannot_redirect_a_pin_or_outlive_close(self):
        with self.assertRaises(TypeError):
            copy(self.remote)
        with self.assertRaises(PlaylistError):
            self.keys('play')
        page = self.keys('down', 'down', 'select').preview
        object.__setattr__(page, 'header', 'Stories · viewer · Public')
        self.assertEqual(self.remote.pin(page).state, 'pinned')
        self.assertEqual([row.id for row in self.rows.home()], [1])
        next_page = self.keys('back', 'down', 'select').preview
        self.assertTrue(self.remote.close())
        self.assertEqual(self.remote.pin(next_page).state, 'closed')

    def test_last_of_one_hundred_lists_by_single_steps_and_page_steps(self):
        items = tuple(Title('movie', i, f'Movie {i}') for i in range(1, 101))
        lists = tuple(Playlist(i, f'List {i}', 'viewer', True, items) for i in range(1, 101))
        for key, steps in (('down', 99), ('right', 10)):
            self.open_lists(lists)
            self.probe.reset_mock()
            with patch.object(self.catalogue, 'find', wraps=self.catalogue.find) as headers, \
                    patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as pages:
                selected = self.keys('down', 'down', *([key] * steps))
                self.assertEqual((selected.page, selected.focus, len(selected.labels)), (10, 9, 10))
                self.assertTrue(selected.labels[9].startswith('List 100 ·'))
                pages.assert_not_called()
                self.assertEqual(headers.call_count, 1 + steps)
                self.assertEqual(self.probe.call_count, 2 * (1 + steps))
                self.assertEqual(len(self.keys('select').preview.cards), 20)
                pages.assert_called_once_with(100, 'all', page=1)
                self.assertEqual(self.keys('back'), selected)
                self.assertEqual((headers.call_count, pages.call_count), (2 + steps, 1))
                self.assertEqual(self.probe.call_count, 2 * (2 + steps) + 4)
