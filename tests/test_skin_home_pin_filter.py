"""Jump from the tab bar to a named visible row without visiting other cards."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_tabs as tabs
from tools.skin_tabs import TabView


class HomePinFilterTests(TestCase):
    def setUp(self):
        case = self.case = tabs.TabTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.items = tuple(replace(row, name='[B]Weekend' if row.id == 100 else row.name,
                                   creator='Guest' if row.id > 89 else 'viewer', private=False)
                           for row in case.items)
        self.editor = case.reopen()
        self.tabs = tabs.SkinTabs(self.editor)
        for row in case.items:
            self.editor.rows.pin(row.id)
        catalogue = self.editor.rows._snapshot()
        self.read = self.enterContext(patch.object(catalogue, 'preview', wraps=catalogue.preview))

    def test_named_last_row_needs_one_read_and_back_keeps_its_focus(self):
        reply = Mock(side_effect=[('filter', ' [b]weekEND '), 0])
        card = self.tabs.press('jump', prompt=reply)
        self.assertEqual(reply.call_args.args, (('1. (B)Weekend · Guest',), 0))
        self.assertEqual(card.window.rows[0].list_id, 100)
        self.read.assert_called_once()
        self.assertEqual(self.read.call_args.args[0], 100)
        self.assertEqual(self.tabs.press('select').state, 'details')
        self.assertEqual(self.tabs.press('back'), card)

    def test_creator_group_respects_visibility_and_needs_a_final_choice(self):
        reply = Mock(side_effect=[('filter', 'guest'), 1, None])
        self.assertEqual(self.tabs.press('jump', prompt=reply), TabView('tab', 101))
        self.assertEqual(reply.call_args_list[1].args[0], ('Rows 1–10', 'Rows 11–11'))
        self.read.assert_not_called()
        self.editor.rows.hide(100)
        reply = Mock(side_effect=[('filter', 'guest'), 9])
        card = self.tabs.press('jump', prompt=reply)
        self.assertEqual(card.window.rows[0].list_id, 99)
        self.assertEqual(reply.call_count, 2)
        self.assertNotIn('Weekend', str(reply.call_args))

    def test_cancel_and_miss_never_open_a_default_row(self):
        for text in ('absent', ' ', 'x' * 129, 'bad\nquery', None, 'Weekend'):
            reply = Mock(side_effect=[('filter', text), None])
            self.assertEqual(self.tabs.press('jump', prompt=reply), TabView('tab', 101))
            self.assertIsNone(self.tabs.active)
        self.read.assert_not_called()

    def test_withdrawal_during_filter_blocks_names_and_nested_navigation(self):
        def change(*_):
            self.assertEqual(self.tabs.press('down'), TabView('busy', 101))
            self.editor.rows._snapshot().revoke(100)
            return 'filter', 'Weekend'

        reply = Mock(side_effect=change)
        self.assertEqual(self.tabs.press('jump', prompt=reply), TabView('selection_lost', 101))
        reply.assert_called_once()
        self.read.assert_not_called()
