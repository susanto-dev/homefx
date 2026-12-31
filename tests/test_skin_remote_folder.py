"""Visit saved Video lists from focused Home cards with fixture readers."""
from unittest import TestCase
from unittest.mock import Mock

from widget_fixtures import WidgetDirectoryFixture
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote, RemoteView


class RemoteFolderTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.scope = ('synthetic-a', 2)
        self.pages = []
        self.read = Mock(wraps=self.library.widget_list)
        self.prepare((Title('movie', 10, 'Movie'), Title('show', 20, 'Series')))

    def prepare(self, titles):
        # Only the second of these otherwise identical pins is saved in Video.
        pins = [Playlist(i, 'Same', 'synthetic-a', True, titles) for i in (2, 1)]
        self.catalogue = PlaylistCatalogue(*self.scope, pins, lambda: self.scope)
        self.home = HomeRows(self.catalogue)
        self.home.pin(2)
        self.home.pin(1)
        self.remote = HomeRemote(self.home)

    def press(self, *keys):
        for key in keys:
            view = self.remote.press(key)
        return view

    def visit(self, **overrides):
        options = dict(snapshot=self.preferences.widget_snapshot, read_list=self.read,
                       show=lambda state, cards: self.pages.append((state, cards)))
        return self.remote.visit_folder(**dict(options, **overrides))

    def test_filtered_second_page_restores_card_and_row_above(self):
        self.items = self.items[1:] + [dict(type='movie', movie=dict(ids=dict(trakt=i), title=f'Film {i}'))
                                       for i in range(1, 23)]
        self.prepare((Title('show', 20, 'Series'),) + tuple(Title('movie', i, 'Film') for i in range(1, 23)))
        above = self.press('select', 'right', 'down', 'right')
        focused = self.press('down', *(['right'] * 21))
        self.assertEqual((focused.control, focused.window.page, focused.card), (202, 2, 1))
        self.assertEqual(self.visit(), focused)
        self.assertEqual(self.pages, [('loading', ()), ('ready', (
            ('movie', 21, 'Film 21'), ('movie', 22, 'Film 22')))])
        self.assertEqual(self.press('up'), above)
        self.assertEqual(self.press('down'), focused)

    def test_only_explicit_action_on_a_card_reads_video(self):
        self.assertEqual(self.visit(), RemoteView('invalid'))
        self.press('select')
        self.assertEqual(self.visit(), RemoteView('invalid'))
        panel = self.press('down', 'down', 'select')
        self.assertEqual(panel.state, 'details')
        self.assertEqual(self.visit(), RemoteView('invalid'))
        self.assertIs(self.remote.panel, panel.panel)
        self.read.assert_not_called()
        focused = self.press('back')
        self.assertEqual(self.visit(), focused)
        self.read.assert_called_once_with(self.preferences.widget_snapshot('synthetic-a')[2][0])
        self.remote.close()
        self.assertEqual(self.visit(), RemoteView('closed'))

    def test_unsaved_pin_never_substitutes_the_saved_neighbour(self):
        self.press('down')
        self.assertEqual(self.visit(), RemoteView('selection_lost'))
        self.assertEqual(self.pages, [('loading', ())])
        self.read.assert_not_called()
        self.assertEqual(self.press('select'), RemoteView('filter', 201))

    def test_picked_series_row_ignores_changes_to_display_coordinates(self):
        self.press('select', 'left')
        focused = self.remote.pick_row(lambda labels: 1)
        self.assertEqual(focused.state, 'card')
        object.__setattr__(focused.window.rows[0], 'list_id', 2)
        object.__setattr__(focused.window, 'page', 2)
        object.__setattr__(focused, 'control', 201)
        back = self.visit()
        self.assertEqual(self.pages, [('loading', ()), ('ready', (('show', 20, 'Synthetic show'),))])
        self.assertEqual((back.control, back.window.rows[0].list_id, back.window.page), (203, 1, 1))
        self.assertEqual(self.press('up'), RemoteView('filter', 203))

    def test_stale_focus_cannot_open_replaced_pin(self):
        self.press('down', 'down')
        self.home.hide(1)
        self.home.pin(1)
        self.assertEqual(self.visit(), RemoteView('selection_lost'))
        self.assertEqual(self.pages, [])
        self.read.assert_not_called()

    def test_profile_change_while_loading_stops_before_video(self):
        self.press('down', 'down')
        snapshot = Mock()
        back = self.visit(snapshot=snapshot, show=lambda *_: setattr(self, 'scope', ('synthetic-b', 2)))
        self.assertEqual(back, RemoteView('selection_lost'))
        snapshot.assert_not_called()
        self.read.assert_not_called()

    def test_withdrawal_or_edit_drops_entire_window_on_back(self):
        changes = {'selected': lambda: self.catalogue.revoke(1),
                   'neighbour': lambda: self.catalogue.revoke(2),
                   'reorder': lambda: self.home.move(1, 0),
                   'deselect': lambda: self.preferences.save('synthetic-a', [])}
        for name, change in changes.items():
            with self.subTest(change=name):
                self.library.select_lists(['trakt-list:1'])
                self.prepare((Title('movie', 10, 'Movie'), Title('show', 20, 'Series')))
                self.press('down', 'down', 'right')
                self.pages.clear()

                def show(state, cards):
                    self.pages.append(state)
                    if state == 'ready':
                        change()

                self.assertEqual(self.visit(show=show), RemoteView('selection_lost'))
                self.assertEqual(self.pages, ['loading', 'ready'])
                self.assertEqual(self.visit(), RemoteView('invalid'))
                self.assertEqual(self.press('select'), RemoteView('filter', 201))

    def test_dialog_and_reentry_cannot_change_focus(self):
        focused = self.press('down', 'down', 'right')
        with self.home._dialog_lock:
            self.assertEqual(self.visit(), RemoteView('busy'))
            self.read.assert_not_called()
        nested = []

        def show(state, cards):
            nested.append((self.visit(), self.press('up'), self.remote.close()))

        self.assertEqual(self.visit(show=show), focused)
        self.assertEqual(nested, [(RemoteView('busy'), RemoteView('busy'), False)] * 2)
        self.assertEqual(self.visit(), focused)
