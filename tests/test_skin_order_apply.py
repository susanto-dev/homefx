"""Stage an earlier reorder after browsing for another pin, even on a miss."""
from unittest import TestCase

import test_skin_order_undo as undo
from tools.skin_order import edit_order


class ContinueOrderTests(TestCase):
    def setUp(self):
        self.flow = undo.OrderUndoTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()
        self.case = self.flow.case

    def test_keep_distant_swap_after_unsuccessful_search_without_selecting_a_placeholder(self):
        swap = ['visible_only', 1, ('page', 10), ('swap', 100)]
        search = [*swap, 'another', ('filter', 'missing')]
        _, original, _, retry = self.flow.measure([*search, ('filter', ''), 100, 'apply'])
        tabs, result, pages, direct = self.flow.measure([*search, 'apply'])
        self.assertEqual((retry, direct), ((9, 13, 2), (7, 11, 2)))
        self.assertEqual((pages[-1].items, pages[-1].selected), ((), None))
        self.assertTrue(pages[-1].can_apply and pages[-1].can_undo)
        self.assertEqual(result, original)
        self.assertEqual(result[1], self.flow.saved[1])
        self.assertEqual(self.case.reopen().rows.settings(), self.flow.saved)
        self.assertTrue(tabs.save())
        self.assertEqual(self.case.reopen().rows.settings(), result)

    def test_group_and_move_survive_scope_change_but_back_discards_both(self):
        steps = [6, 'first', 'another', ('filter', 'Mira'), 'matches_first', 'another', 'visible_only']
        self.assertEqual(self.case.play(*steps, 'back'), 'cancelled')
        self.assertEqual(self.case.rows.settings(), self.flow.saved)
        self.assertEqual(self.case.play(*steps, 'apply'), 'changed')
        self.assertEqual([row.id for row, _ in self.case.rows.settings()][:4], [6, 2, 4, 8])
        self.assertIsNone(self.case.pages[-1].selected)
        self.assertTrue(self.case.pages[-1].can_apply)

    def test_no_edit_does_not_enable_apply_and_hidden_withdrawal_blocks_staging(self):
        self.assertEqual(self.case.play(1, 'first', 'another', 'apply'), 'cancelled')
        self.assertFalse(self.case.pages[-1].can_apply)
        actions = iter(['visible_only', 1, 'last', 'another', 'apply'])

        def prompt(page):
            action = next(actions)
            if action == 'apply':
                self.assertTrue(page.can_apply)
                self.case.rows._snapshot().revoke(2)
            return action

        self.assertEqual(edit_order(self.case.editor, prompt), 'stale')
        self.assertEqual(self.case.reopen().rows.settings(), self.flow.saved)
