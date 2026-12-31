"""Move between four offline sections without preloading other tabs."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_source import local
from tools import skin_unified_search as search
from tools.skin_source import SkinSource
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs, TabView


class TabTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        self.items = tuple(Playlist(i, f'List {i}', 'viewer', True,
                                    (Title('movie', i, f'Night {i}'),)) for i in range(1, 101))
        self.editor = self.reopen()
        self.tabs = SkinTabs(self.editor)
        self.probe.reset_mock()

    def reopen(self):
        return SavedHome(self.path, PlaylistCatalogue(*self.scope, self.items, self.probe))

    def press(self, *keys):
        for key in keys:
            view = self.tabs.press(key)
        return view

    def test_wrapping_does_not_load_lists_or_search(self):
        for number in (102, 103, 104, 101):
            self.assertEqual(self.press('right'), TabView('tab', number))
        self.assertEqual(self.press('left', 'down', 'right'), TabView('settings', 502))
        prompt = Mock()
        self.tabs.press('select', prompt=prompt)
        prompt.assert_not_called()
        self.assertFalse(self.tabs.save())
        self.assertEqual(self.press('up', 'right'), TabView('tab', 101))
        self.probe.assert_not_called()

    def test_visible_rows_persist_and_only_chosen_row_opens(self):
        for i in range(1, 101):
            self.editor.rows.pin(i)
        self.editor.save()
        self.press('left', 'down')
        actions = iter(('clear', ('filter', 'List 99'), 99, 'apply'))

        def prompt(_):
            self.assertEqual(self.tabs.press('back').state, 'busy')
            self.assertFalse(self.tabs.save())
            return next(actions)

        catalogue = self.editor.rows._snapshot()
        with patch.object(catalogue, 'preview', wraps=catalogue.preview) as read:
            self.assertEqual(self.tabs.press('select', prompt=prompt).state, 'changed')
            self.assertTrue(self.tabs.save())
            read.assert_not_called()
            card = self.press('up', 'right', 'down')
            self.assertEqual(card.window.rows[0].list_id, 99)
            self.assertEqual(read.call_count, 1)
        old = self.tabs.active
        self.assertEqual(self.press('back'), TabView('tab', 101))
        self.assertEqual(old.press('down').state, 'closed')
        self.assertEqual([item.id for item in self.reopen().rows.home()], [99])

    def test_find_pin_review_and_remove_without_opening_neighbouring_rows(self):
        self.editor.rows.pin(1)
        self.editor.rows.pin(2)
        self.editor.rows.hide(2)
        self.editor.save()
        self.press('right', 'down')
        catalogue = self.editor.rows._snapshot()
        with patch.object(catalogue, 'preview', wraps=catalogue.preview) as read:
            self.assertEqual(self.tabs.active.find('List 99').state, 'list')
            view = self.press('select')
            self.assertEqual(self.tabs.active.pin(view.preview).state, 'pinned')
            self.assertEqual(read.call_count, 2)
            self.assertEqual(self.press('back', 'back', 'back'), TabView('tab', 102))
            self.press('left', 'left', 'down')
            self.assertTrue(self.tabs.save())
            replies = iter((1, 2, 'review', 'apply'))
            pages = []

            def confirm(page):
                pages.append(page)
                self.assertFalse(self.tabs.save())
                return next(replies)

            self.assertEqual(self.tabs.unpin(confirm), 'changed')
            self.assertTrue(pages[-1].reviewing)
            self.assertEqual([item[0] for item in pages[-1].items], [1, 2])
            self.assertEqual(len(self.reopen().rows.settings()), 3)
            self.assertTrue(self.tabs.save())
            self.assertEqual(read.call_count, 2)
            self.assertEqual(self.press('up', 'right', 'down').window.rows[0].list_id, 99)
            self.assertEqual(read.call_count, 3)
        reopened = self.reopen().rows
        self.assertEqual([row.id for row, _ in reopened.settings()], [99])
        self.assertEqual(len(reopened.playlists()), 100)
        self.assertEqual(self.tabs.unpin(confirm), 'invalid')

    def test_preview_and_pin_then_return_to_home(self):
        view = self.press('right', 'down', 'down', 'select')
        self.assertEqual(view.state, 'preview')
        old = self.tabs.active
        self.assertEqual(old.pin(view.preview).state, 'pinned')
        self.assertEqual(self.press('back', 'back', 'back'), TabView('tab', 102))
        self.assertEqual(old.press('down').state, 'closed')
        self.assertEqual(self.press('left', 'down').state, 'card')

    def test_search_input_back_restores_tab_without_a_fixture_request(self):
        self.assertEqual(self.press('right', 'right', 'down').state, 'input')
        self.probe.assert_not_called()
        search = self.tabs.active
        self.assertTrue(search.edit(402, 'Night 99'))
        with patch('tools.skin_unified_search._trakt_page') as scan:
            self.assertEqual(search.flush().state, 'card')
            self.assertEqual(self.press('select').state, 'details')
            self.assertEqual(self.press('back', 'back', 'back'), TabView('tab', 103))
            scan.assert_not_called()
        self.assertIsNone(self.tabs.active)
        self.assertFalse(search.edit(401, 'Night'))
        self.assertEqual(self.press('right'), TabView('tab', 104))

    def test_invalid_key_does_not_advance_focus(self):
        with self.assertRaises(PlaylistError):
            self.tabs.press('play')
        self.assertEqual(self.press('right'), TabView('tab', 102))

    def test_explicit_search_to_video_stays_in_search_until_recording_returns(self):
        self.press('right', 'right', 'down')
        controller = self.tabs.active
        reader = Mock(side_effect=lambda title: [local(title)])
        source = SkinSource(self.editor.rows, lambda: False)
        fixture = (Title('movie', 208, 'Night ferry'), Title('movie', 209, 'Night road'))
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            controller.edit(401, 'Night')
            controller.flush()
            self.assertEqual(self.press('right', 'down').state, 'search_trakt')
            scan.assert_not_called()
            self.assertEqual(self.tabs.press('select', fixture=fixture).source, 'trakt')
            panel = self.press('right', 'select').panel
            self.assertEqual(panel.title, 'Night road')
            reader.assert_not_called()
            self.assertEqual(controller.request_sources(panel, source, requested=True,
                             scope='local', local=reader, picker=lambda *_: 0), 'accepted')
            reader.assert_called_once_with(dict(kind='movie', trakt_id=209))
            handle = source.local_callbacks
            handle.callback('onAVStarted')()
            stop = handle.callback('onPlayBackStopped')
            self.assertEqual(self.press('back').state, 'busy')
            self.assertIsNone(controller.take_focus(handle))
            stop()
            restored = controller.take_focus(handle)
            self.assertEqual((restored.source, restored.card), ('trakt', 1))
            self.assertIsNone(controller.take_focus(handle))
            self.assertEqual(self.press('back', 'up').card, 1)
            self.assertEqual(self.press('back', 'back'), TabView('tab', 103))
            self.assertEqual(scan.call_count, 1)

    def test_display_can_stage_a_far_move_then_save_explicitly(self):
        for item in self.items:
            self.editor.rows.pin(item.id)
        self.editor.save()
        actions = iter((('filter', 'List 99'), 99, 'first', 'apply'))
        self.assertEqual(self.tabs.reorder(lambda _: next(actions)), 'invalid')
        self.press('left', 'down')
        self.assertEqual(self.tabs.reorder(lambda _: next(actions)), 'changed')
        self.assertEqual(self.reopen().rows.home()[0].id, 1)
        self.assertTrue(self.tabs.save())
        self.assertEqual(self.reopen().rows.home()[0].id, 99)
        self.assertEqual(self.press('up', 'right', 'down').window.rows[0].list_id, 99)
