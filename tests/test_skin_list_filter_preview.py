"""Change the My List media filter while keeping the same list and visible title."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title


class FilterPreviewTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        titles = tuple(Title(kind, i, f'{kind} {i}') for i in range(1, 1001) for kind in ('show', 'movie'))
        lists = [Playlist(i, f'Shelf {i}', 'viewer', True, titles[:1 if i <= 15 else 2])
                 for i in range(1, 100)]
        lists.append(Playlist(100, 'Shelf 100', 'viewer', True, titles))
        self.lists = lists
        self.reset_rows()

    def reset_rows(self):
        self.probe = Mock(return_value=self.scope)
        self.catalogue = PlaylistCatalogue(*self.scope, self.lists, self.probe)
        self.rows = HomeRows(self.catalogue)

    def open_last(self):
        remote = ListRemote(self.rows)
        remote.press('down')
        remote.find('Shelf')
        remote.jump_menu(Mock(side_effect=[9, 9]))
        remote.press('select')
        view = remote.find_title('movie 999')
        self.assertEqual((view.page, view.focus), (100, 17))
        self.probe.reset_mock()
        return remote, view

    def test_one_filter_change_instead_of_reopening_list_and_finding_title_again(self):
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            remote, _ = self.open_last()
            read.reset_mock()
            for key in ('back', 'back', 'right'):
                remote.press(key)
            remote.find('Shelf')
            prompt = Mock(side_effect=[8, 4])
            header = remote.jump_menu(prompt)
            remote.press('select')
            baseline = remote.find_title('movie 999')
            self.assertEqual((prompt.call_count, read.call_count, self.probe.call_count), (2, 2, 20))

            remote, initial = self.open_last()
            read.reset_mock()
            movies = remote.filter_preview(302)
            self.assertEqual(movies, replace(baseline, matched=None))
            self.assertEqual((movies.page, movies.focus), (50, 18))
            read.assert_called_once_with(100, 'movie', page=50)
            self.assertEqual(self.probe.call_count, 8)
            self.assertEqual(remote.pin(initial.preview).state, 'invalid')
            self.assertEqual(remote.filter_preview(301), replace(initial, matched=None))
            self.assertEqual(remote.filter_preview(302), movies)
            self.assertEqual(remote.press('back'), header)
            self.assertEqual(remote.press('back'), ListView('filter', 302))
            self.assertEqual(self.rows.settings(), ())

    def test_hidden_title_cannot_transfer_focus_to_a_show_with_the_same_number(self):
        remote, _ = self.open_last()
        shows = remote.filter_preview(303)
        self.assertEqual((shows.control, shows.page, shows.focus), (303, 1, None))
        self.assertFalse(remote._can_decorate(shows))
        chosen = remote.pick_title(Mock(side_effect=[1, 3]))
        self.assertEqual(chosen.preview.cards[chosen.focus][:2], ('show', 14))
        mixed = remote.filter_preview(301)
        self.assertEqual((mixed.page, mixed.focus), (2, 6))
        self.assertEqual(mixed.preview.cards[mixed.focus][:2], ('show', 14))
        self.assertEqual(remote.pin(mixed.preview).state, 'pinned')
        self.assertEqual([(row.id, visible) for row, visible in self.rows.settings()], [(100, True)])

    def test_change_after_missed_find_keeps_header_query_but_not_old_title(self):
        remote = ListRemote(self.rows)
        remote.press('down')
        original = remote.find('Shelf 100')
        remote.press('select')
        remote.find_title('movie 999')
        self.assertFalse(remote.find_title('absent').matched)
        movies = remote.filter_preview(302)
        self.assertEqual((movies.page, movies.focus, movies.matched), (1, None, None))
        self.assertEqual(remote.press('back'), replace(original, control=302))

    def test_unavailable_filter_keeps_the_list_and_never_broadens_visibility(self):
        remote = ListRemote(self.rows)
        remote.press('down')
        remote.press('down')
        show_only = remote.press('select')
        self.assertIs(remote.filter_preview(302).preview, show_only.preview)
        for control in (True, 302.0, 304, 305, 401):
            self.assertEqual(remote.filter_preview(control), ListView('invalid'))
        self.assertEqual(remote.press('back').focus, 0)
        self.assertEqual(remote.filter_preview(302), ListView('invalid'))
        search = ListRemote.for_search(self.rows, 'Shelf', 401)
        search.press('down')
        search.press('select')
        self.assertEqual(search.filter_preview(302), ListView('invalid'))

    def test_withdrawal_during_header_offset_or_preview_recheck_retires_old_display(self):
        for tick in (2, 4, 6, 8):
            with self.subTest(tick=tick):
                self.reset_rows()
                remote, initial = self.open_last()

                def withdraw():
                    if self.probe.call_count == tick:
                        self.catalogue.revoke(100)
                    return self.scope

                self.probe.side_effect = withdraw
                self.assertEqual(remote.filter_preview(302).state, 'selection_lost')
                self.assertEqual(remote.pin(initial.preview).state, 'invalid')
                self.assertEqual(self.rows.settings(), ())
