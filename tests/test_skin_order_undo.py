"""Correct one Settings reorder without replaying earlier draft changes."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_order as order
from tools.skin_order import edit_order
from tools.skin_tabs import SkinTabs


class OrderUndoTests(TestCase):
    def setUp(self):
        case = self.case = order.OrderTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.pin(100)
        self.saved = case.rows.settings()

    def measure(self, *rounds):
        editor = self.case.reopen()
        tabs = SkinTabs(editor)
        tabs.press('left')
        tabs.press('down')
        source = editor.rows._snapshot()
        pages = []
        with (patch.object(source, '_probe', wraps=source._probe) as probes,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers,
              patch.object(source, 'preview') as preview):
            for replies in rounds:
                prompt = Mock(side_effect=replies)
                self.assertEqual(tabs.reorder(prompt), 'cancelled' if replies[-1] == 'back' else 'changed')
                pages.extend(call.args[0] for call in prompt.call_args_list)
            preview.assert_not_called()
        return tabs, editor.rows.settings(), pages, (len(pages), probes.call_count, headers.call_count)

    def test_undo_group_preserves_distant_swap_without_restarting_or_saving(self):
        swap = ['visible_only', 1, ('page', 10), ('swap', 100)]
        mistaken = [*swap, 'another', ('filter', 'Mira'), ('page', 5), 'matches_first']
        _, replayed, _, restart = self.measure([*mistaken, 'back'], [*swap, 'apply'])
        tabs, corrected, pages, undo = self.measure([*mistaken, 'undo', 'apply'])
        self.assertEqual((restart, undo), ((14, 22, 4), (10, 14, 2)))
        self.assertEqual(corrected, replayed)
        self.assertEqual(corrected, self.saved[-1:] + self.saved[1:-1] + self.saved[:1])
        self.assertEqual(pages[-2].leading_matches, 49)
        self.assertTrue(pages[-2].can_undo)
        restored = pages[-1]
        self.assertEqual((restored.items, restored.page, restored.matches), (pages[-3].items, 5, 49))
        self.assertTrue(restored.visible_only and restored.can_group and restored.can_apply)
        self.assertFalse(restored.can_undo)
        self.assertEqual(self.case.reopen().rows.settings(), self.saved)
        self.assertTrue(tabs.save())
        self.assertEqual(self.case.reopen().rows.settings(), corrected)

    def test_correct_swap_after_switching_scope_restores_filter_and_visible_slots(self):
        case = self.case
        self.assertEqual(case.play('visible_only', 1, 'last', 'another', 100, ('filter', 'Mira'),
                                   ('page', 5), ('swap', 98), 'another', 'all_pins', 'undo',
                                   ('swap', 96), 'apply'), 'changed')
        before, restored = case.pages[7], case.pages[11]
        self.assertEqual((restored.items, restored.review), (before.items, before.review))
        self.assertEqual((restored.page, restored.selected, restored.visible_only), (5, 100, True))
        self.assertFalse(restored.can_undo)
        self.assertTrue(case.pages[-1].can_undo)
        self.assertEqual(case.rows.settings()[1], self.saved[1])
        self.assertEqual([row.id for row in case.rows.home()][-6:], [100, 97, 98, 99, 96, 1])

    def test_no_op_does_not_replace_undo_and_restores_both_review_positions(self):
        case = self.case
        self.assertEqual(case.play(1, ('page', 10), ('swap', 100), 'first', 'first', 'undo', 'apply'),
                         'changed')
        self.assertEqual(case.pages[-1].review, case.pages[3].review)
        self.assertEqual(case.rows.settings(), self.saved[-1:] + self.saved[1:-1] + self.saved[:1])
        marker = case.rows.revision
        self.assertEqual(case.play(100, 'last', 'undo', 'apply'), 'unchanged')
        self.assertIs(case.rows.revision, marker)

    def test_unavailable_second_undo_or_back_cancels_the_entire_preview(self):
        case = self.case
        marker = case.rows.revision
        for steps in (('undo',), (1, 'first', 'undo'), (1, 'last', 'first', 'undo', 'undo'),
                      (1, 'last', 'first', 'undo', 'back')):
            with self.subTest(steps=steps):
                self.assertEqual(case.play(*steps), 'cancelled')
                self.assertIs(case.rows.revision, marker)
                self.assertEqual(case.rows.settings(), self.saved)

    def test_hidden_pin_withdrawal_during_undo_blocks_redisplay_and_apply(self):
        case = self.case
        actions = iter(('visible_only', 1, 'last', 'undo', 'apply'))
        pages = []

        def prompt(page):
            pages.append(page)
            reply = next(actions)
            if reply == 'undo':
                case.rows._snapshot().revoke(2)
            return reply

        self.assertEqual(edit_order(case.editor, prompt), 'stale')
        self.assertEqual(len(pages), 4)
        self.assertEqual(case.reopen().rows.settings(), self.saved)
