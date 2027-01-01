"""Reorder sparse Home rows in one Settings review with hidden pins left in place."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_order as order
from tools.skin_tabs import SkinTabs


class VisibleOrderTests(TestCase):
    def setUp(self):
        case = self.case = order.OrderTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.pin(100)
        self.rows = case.rows
        for row in self.rows.home():
            if row.id not in (1, 27, 52, 84, 100):
                self.rows.hide(row.id)
        case.editor.save()
        self.original = self.rows.settings()
        self.tabs = SkinTabs(case.editor)
        self.tabs.press('left')
        self.tabs.press('down')

    def test_two_moves_in_one_review_then_save_and_restart(self):
        replies = iter(('visible_only', 100, 'first', 'another', 1, 'last', 'apply'))
        pages = []

        def prompt(page):
            pages.append(page)
            return next(replies)

        source = self.rows._snapshot()
        with patch.object(source, 'preview') as read, patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers:
            self.assertEqual(self.tabs.reorder(prompt), 'changed')
            self.assertEqual(headers.call_count, 2)
            read.assert_not_called()
        self.assertEqual(len(pages), 7)
        self.assertTrue(all(p.visible_only and p.total == 5 for p in pages[1:]))
        self.assertEqual([v[3] for v in pages[-1].items], [1, 2, 3, 4, 5])
        self.assertEqual(self.case.reopen().rows.settings(), self.original)
        self.assertTrue(self.tabs.save())
        restored = self.case.reopen().rows
        self.assertEqual([r.id for r in restored.home()], [100, 27, 52, 84, 1])
        for before, after in zip(self.original, restored.settings()):
            if not before[1]:
                self.assertEqual(after, before)

    def test_scope_changes_keep_draft_and_filter_positions(self):
        self.assertEqual(self.case.play('visible_only', ('filter', 'Harbor [84]'), 84, ('position', 2),
                                        'another', 'all_pins', 2, 'first', 'another', 'visible_only',
                                        52, 'first', 'apply'), 'changed')
        self.assertEqual(self.case.pages[2].items[0][-1], 4)
        self.assertEqual(self.rows.settings()[0], self.original[1])
        self.assertEqual([r.id for r in self.rows.home()], [52, 1, 84, 27, 100])

    def test_invalid_hidden_or_cancelled_second_move_rolls_back_entire_dialog(self):
        for action in (2, 'back', None, ('position', 2)):
            self.assertEqual(self.case.play('visible_only', 100, 'first', 'another', action), 'cancelled')
            self.assertEqual(self.rows.settings(), self.original)
        self.assertEqual(self.case.play('visible_only', 100, ('position', 6)), 'cancelled')

    def test_withdrawn_hidden_pin_invalidates_the_whole_review(self):
        def prompt(page):
            if page.selected:
                self.rows._snapshot().revoke(2)
                return 'apply'
            return 100 if page.visible_only else 'visible_only'

        self.assertEqual(self.tabs.reorder(prompt), 'stale')
        self.assertEqual(self.case.reopen().rows.settings(), self.original)
