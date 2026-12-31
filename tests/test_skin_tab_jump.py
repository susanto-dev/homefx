"""One remote command reaches a chosen row or page without loading neighbours."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs, TabView


class TabJumpTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.scope = ('viewer', 1)
        self.items = tuple(Title('movie', i, f'Night {i}') for i in range(1, 1984))
        pins = [Playlist(i, f'Row {i}', 'viewer', True, (Title('show', i, 'Day'),)) for i in range(1, 100)]
        pins.append(Playlist(100, 'Night', 'viewer', True, self.items))
        self.catalogue = PlaylistCatalogue(*self.scope, pins, lambda: self.scope)
        editor = SavedHome(folder, self.catalogue)
        for pin in pins:
            editor.rows.pin(pin.id)
        self.editor = editor
        self.tabs = SkinTabs(editor)
        self.press = self.tabs.press
        self.preview = self.enterContext(patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview))

    def test_home_tab_to_last_pin_then_last_page_reads_only_those_two_previews(self):
        prompt = Mock(side_effect=[9, 9, 9, 9])
        first = self.press('jump', prompt=prompt)
        self.assertEqual((first.window.rows[0].list_id, first.window.page), (100, 1))
        last = self.press('jump', prompt=prompt)
        self.assertEqual((last.window.rows[0].list_id, last.window.page, last.card), (100, 100, 0))
        self.assertEqual([(len(call.args[0]), call.args[1]) for call in prompt.call_args_list], [(10, 0)] * 4)
        self.assertEqual([call.args[0] for call in self.preview.call_args_list], [100, 100])
        self.preview.reset_mock()
        sequential = SkinTabs(self.editor)
        for _ in range(100):
            sequential.press('down')
        for _ in range(1980):
            reached = sequential.press('right')
        self.assertEqual(reached, last)
        self.assertEqual(self.preview.call_count, 199)
        self.assertEqual(self.press('select').panel.title, 'Night 1981')
        self.assertEqual(self.press('jump', prompt=prompt).state, 'invalid')
        self.assertEqual(prompt.call_count, 4)
        self.assertEqual(self.press('back'), last)
        self.assertEqual(self.press('back'), TabView('tab', 101))

    def test_cancel_or_failed_prompt_retains_tab_and_rejects_nested_keys(self):
        nested = []

        def cancel(labels, focus):
            nested.append((self.press('right'), self.press('jump', prompt=cancel)))
            return 9 if labels[0].startswith('Rows') else None

        self.assertEqual(self.press('jump', prompt=cancel), TabView('tab', 101))
        self.assertEqual(nested, [(TabView('busy', 101), TabView('busy', 101))] * 2)
        self.assertEqual(self.press('jump', prompt=Mock(side_effect=RuntimeError())), TabView('tab', 101))
        self.assertIsNone(self.tabs.active)
        self.preview.assert_not_called()
        self.assertEqual(self.press('right'), TabView('tab', 102))

    def test_home_filter_keeps_its_kind_and_cancel_stays_on_filter(self):
        self.press('select')
        movies = self.press('right')
        self.assertEqual(self.press('jump', prompt=Mock(return_value=None)), movies)
        self.preview.assert_not_called()
        choose = Mock(return_value=0)
        view = self.press('jump', prompt=choose)
        choose.assert_called_once_with(('1. Night · viewer',), 0)
        self.assertEqual(view.window.rows[0].list_id, 100)
        self.assertEqual(self.press('up'), movies)

    def test_profile_switch_during_direct_jump_clears_private_display(self):
        def change(labels, focus):
            self.scope = ('other', 2)
            return 9

        prompt = Mock(side_effect=change)
        self.assertEqual(self.press('jump', prompt=prompt), TabView('selection_lost', 101))
        self.assertIsNone(self.tabs.active)
        prompt.assert_called_once()
        self.preview.assert_not_called()

    def test_my_list_preview_jumps_without_opening_another_list(self):
        self.press('right')
        self.press('down')
        header = self.tabs.active.find('Night')
        self.press('select')
        last = self.press('jump', prompt=Mock(side_effect=[9, 9]))
        self.assertEqual((last.page, last.preview.cards[-1][1]), (100, 1983))
        self.assertEqual([call.args[0] for call in self.preview.call_args_list], [100, 100])
        self.assertEqual(self.press('back'), header)

    def test_search_jump_never_initiates_or_repeats_a_trakt_request(self):
        self.press('right')
        self.press('right')
        self.press('down')
        search = self.tabs.active
        search.edit(402, 'Night')
        search.flush()
        self.press('right')
        with patch.object(skin_unified_search, '_trakt_page', wraps=skin_unified_search._trakt_page) as lookup:
            with patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as local:
                last = self.press('jump', prompt=Mock(side_effect=[9, 9]))
                self.assertEqual((last.page, last.card), (100, 1))
                self.assertEqual(self.press('jump', prompt=Mock(side_effect=[1, None])), last)
                local.assert_called_once()
                self.assertEqual(local.call_args.kwargs['page'], 100)
            self.assertEqual(self.press('down').state, 'search_trakt')
            prompt = Mock()
            self.assertEqual(self.press('jump', prompt=prompt, fixture=self.items).state, 'invalid')
            prompt.assert_not_called()
            lookup.assert_not_called()
            self.assertEqual(self.press('select', fixture=self.items).source, 'trakt')
            result = self.press('jump', prompt=Mock(side_effect=[9, 9]))
            self.assertEqual((result.source, result.page), ('trakt', 100))
            self.assertEqual(self.press('select').panel.title, 'Night 1981')
            self.assertEqual(self.press('back'), result)
            self.assertEqual(self.press('back').state, 'search_trakt')
            self.assertEqual(self.press('up'), last)
            lookup.assert_called_once()
        self.preview.assert_not_called()

    def test_no_visible_rows_never_falls_through_to_other_lists(self):
        for item in range(1, 101):
            self.editor.rows.hide(item)
        prompt = Mock()
        self.assertEqual(self.press('jump', prompt=prompt), TabView('tab', 101))
        self.assertIsNone(self.tabs.active)
        prompt.assert_not_called()
        self.preview.assert_not_called()

    def test_unavailable_shortcuts_do_not_open_dialogs(self):
        self.assertEqual(self.press('jump'), TabView('invalid', 101))
        prompt = Mock()
        for key in ('right', 'right', 'right', 'down', 'right'):
            current = self.press(key)
            self.assertEqual(self.press('jump', prompt=prompt), TabView('invalid', current.control))
        prompt.assert_not_called()
        self.preview.assert_not_called()
