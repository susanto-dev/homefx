"""Correct a filtered pin selection before moving it in Settings."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_order as order
from tools.skin_tabs import SkinTabs


class OrderReselectTests(TestCase):
    def setUp(self):
        self.case = order.OrderTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.pin(100)

    def run_dialog(self, *extra):
        editor = self.case.reopen()
        tabs = SkinTabs(editor)
        tabs.press('left')
        tabs.press('down')
        source = editor.rows._snapshot()
        prompt = Mock(side_effect=['visible_only', ('filter', 'Mira'), ('page', 5), 98, 'another',
                                   *extra, 84, 'first', 'apply'])
        with (patch.object(source, '_probe', wraps=source._probe) as checks,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers,
              patch.object(source, 'preview') as preview):
            self.assertEqual(tabs.reorder(prompt), 'changed')
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
        return tabs, editor.rows.settings(), [call.args[0] for call in prompt.call_args_list], checks.call_count

    def test_another_returns_to_the_same_creator_page_without_retyping(self):
        before = self.case.rows.settings()
        _, repeated, long_path, long_checks = self.run_dialog(('filter', 'Mira'), ('page', 5))
        tabs, changed, pages, checks = self.run_dialog()
        self.assertEqual(pages[5], pages[3])
        self.assertEqual((pages[5].page, pages[5].matches, pages[5].total), (5, 49, 99))
        self.assertEqual((len(long_path), long_checks, len(pages), checks), (10, 14, 8, 12))
        self.assertEqual(changed, repeated)
        self.assertEqual(changed[0][0].id, 84)
        self.assertEqual(changed[1], before[1])
        self.assertEqual(self.case.reopen().rows.settings(), before)
        self.assertTrue(tabs.save())
        self.assertEqual(self.case.reopen().rows.settings(), changed)

    def test_destination_navigation_or_move_replaces_the_original_filter(self):
        for actions, matches in ((['previous'], 100), ([('filter', 'missing')], 0), (['first'], 100),
                                 (['last', 'undo'], 100)):
            with self.subTest(actions=actions):
                self.assertEqual(self.case.play(('filter', 'Mira'), ('page', 5), 98, *actions, 'another',
                                                'back'), 'cancelled')
                self.assertEqual(self.case.pages[-1].matches, matches)
                self.assertIsNone(self.case.pages[-1].selected)

    def test_hidden_pin_withdrawal_stops_before_return(self):
        source = self.case.rows._snapshot()
        prompts = []

        def prompt(page):
            prompts.append(page)
            if page.selected is not None:
                source.revoke(2)
                return 'another'
            return ('filter', 'Mira') if len(prompts) == 1 else 4

        self.assertEqual(order.edit_order(self.case.editor, prompt), 'stale')
        self.assertEqual(len(prompts), 3)
