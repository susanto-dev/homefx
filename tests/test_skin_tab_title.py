"""The same remote action addresses a visible title without requesting a source."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote_reference as reference
import test_skin_tab_jump as jump
from tools.skin_tabs import TabView


class TabTitleTests(TestCase):
    def setUp(self):
        self.case = jump.TabJumpTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs
        self.press = self.tabs.press

    def test_one_command_across_home_my_list_and_search(self):
        prompt = Mock(side_effect=[1, 9] * 3)
        home = self.press('jump', prompt=Mock(side_effect=[9, 9]))
        self.assertEqual(self.press('title', prompt=prompt).panel.title, 'Night 20')
        self.assertEqual(self.press('back'), replace(home, card=19))
        self.press('back')
        self.press('right')
        self.press('down')
        header = self.tabs.active.find('Night')
        preview = self.press('select')
        self.case.preview.reset_mock()
        self.assertEqual(self.press('title', prompt=prompt), replace(preview, focus=19))
        self.case.preview.assert_not_called()
        self.assertEqual(self.press('back'), header)
        self.press('back')
        self.press('up')
        self.press('right')
        self.press('down')
        search = self.tabs.active
        search.edit(402, 'Night')
        card = search.flush()
        with patch.object(self.case.catalogue, 'search_titles') as scan:
            self.assertEqual(self.press('title', prompt=prompt).panel.title, 'Night 20')
            self.assertEqual(self.press('back'), replace(card, card=19))
            scan.assert_not_called()
        self.assertEqual(prompt.call_count, 6)

    def test_my_list_cancel_retains_find_and_blocks_nested_commands(self):
        self.press('right')
        self.press('down')
        self.tabs.active.find('Night')
        self.press('select')
        found = self.tabs.active.find_title('Night 12')
        nested = []

        def cancel(labels, focus):
            nested.append((self.press('back').state, self.tabs.active.pin(found.preview).state, focus))
            return 1 if len(labels) == 2 else None

        self.assertEqual(self.press('title', prompt=cancel), found)
        self.assertEqual(nested, [('busy', 'busy', 1), ('busy', 'busy', 1)])
        self.assertEqual(self.tabs.active.find_title('Night 12').page, 6)

    def test_reference_uses_plain_labels_and_account_loss_clears_preview(self):
        case = reference.RemoteReferenceTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        first = case.remote.open_reference(reference.REFERENCE)
        prompt = Mock(side_effect=[1, 9])
        self.assertEqual(case.tabs.press('title', prompt=prompt), replace(first, focus=19))
        self.assertEqual(prompt.call_args.args[0][-1], '20 · Series · (Clip 20)')
        self.assertFalse(case.editor.rows.home())

        def leave(*_):
            case.probe.return_value = ('other', 5)
            return 1

        prompt = Mock(side_effect=leave)
        self.assertEqual(case.tabs.press('title', prompt=prompt).state, 'selection_lost')
        prompt.assert_called_once()
        self.assertEqual(case.remote.pin(first.preview).state, 'invalid')

    def test_title_requires_a_visible_row(self):
        prompt = Mock()
        self.assertEqual(self.press('title', prompt=prompt), TabView('invalid', 101))
        self.press('right')
        self.press('down')
        self.press('select')
        self.assertEqual(self.press('title', prompt=prompt).state, 'invalid')
        prompt.assert_not_called()
