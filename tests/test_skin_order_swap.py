"""Exchange two displayed pins across pages, with a separate review and Save."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_order as order
from tools.skin_order import edit_order
from tools.skin_tabs import SkinTabs


class SwapTests(TestCase):
    def setUp(self):
        case = self.case = order.OrderTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.pin(100)

    def measure(self, *actions):
        editor = self.case.reopen()
        tabs = SkinTabs(editor)
        tabs.press('left')
        tabs.press('down')
        source = editor.rows._snapshot()
        prompt = Mock(side_effect=actions)
        with (patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers,
              patch.object(source, 'preview') as previews):
            self.assertEqual(tabs.reorder(prompt), 'changed')
            self.assertEqual((headers.call_count, previews.call_count), (2, 0))
        pages = [call.args[0] for call in prompt.call_args_list]
        self.assertTrue(all(len(page.items) <= 10 for page in pages))
        return tabs, editor.rows.settings(), pages

    def compare(self, *navigation):
        before = self.case.rows.settings()
        _, moved, original = self.measure('visible_only', 1, 'last', 'another', 100, 'first', 'apply')
        tabs, swapped, pages = self.measure('visible_only', 1, *navigation, ('swap', 100), 'apply')
        self.assertEqual(len(original), 7)
        self.assertEqual(swapped, moved)
        self.assertEqual(swapped, before[-1:] + before[1:-1] + before[:1])
        self.assertEqual(self.case.reopen().rows.settings(), before)
        self.assertTrue(tabs.save())
        self.assertEqual(self.case.reopen().rows.settings(), swapped)
        return pages

    def test_page_ten_exchange_leaves_every_intermediate_slot_in_place(self):
        pages = self.compare(('page', 10))
        self.assertEqual([page.page for page in pages], [1, 1, 1, 10, 10])
        first, last = pages[1].items[0], pages[-2].items[-1]
        self.assertEqual(pages[-2].review, (first,))
        self.assertEqual(pages[-1].review, ((*first[:3], 99), (*last[:3], 1)))
        self.assertEqual(pages[-1].items[-1], pages[-1].review[0])
        self.assertNotIn('Harbor', repr(pages[-1]))

    def test_sparse_home_needs_four_replies_and_keeps_all_95_hidden_pins(self):
        for row in self.case.rows.home():
            if row.id not in (1, 27, 52, 84, 100):
                self.case.rows.hide(row.id)
        self.case.editor.save()
        pages = self.compare()
        self.assertEqual(len(pages), 4)
        self.assertEqual([item[0] for item in pages[-1].items], [100, 27, 52, 84, 1])

    def test_reverse_navigation_after_filter_uses_displayed_ids_and_resets_review(self):
        case = self.case
        self.assertEqual(case.play(('filter', 'Harbor [11]'), 11, 'previous', ('swap', 2), 'next',
                                   'another', 12, 'apply'), 'changed')
        self.assertEqual(case.pages[3].selected, 11)
        self.assertEqual([(key, visible, position) for key, _, visible, position in case.pages[5].review],
                         [(11, True, 2), (2, False, 11)])
        self.assertEqual(case.pages[6].review, ())
        self.assertEqual(case.pages[-1].review, (case.pages[-1].items[1],))
        self.assertEqual([row.id for row, _ in case.rows.settings()][:12], [1, 11, *range(3, 11), 2, 12])

    def test_invalid_or_cancelled_swap_discards_all_draft_moves(self):
        case = self.case
        marker = case.rows.revision
        for replies in ((('swap', 1),), (1, ('swap', 1)), (3, ('swap', True)), (1, ('swap', 100)),
                        (1, ('page', 10), ('swap', 3)), (1, ('page', 11)), (1, ('swap', 2)),
                        (1, ('swap', 3), 'back'), (1, ('swap', 3), 'another', 4, ('swap', 2))):
            with self.subTest(replies=replies):
                self.assertEqual(case.play('visible_only', *replies, 'apply'), 'cancelled')
                self.assertEqual(len(case.pages), 1 + len(replies))
                self.assertIs(case.rows.revision, marker)
        self.assertEqual(case.rows.settings(), case.reopen().rows.settings())

    def test_hidden_withdrawal_during_final_review_blocks_even_an_approved_exchange(self):
        case = self.case
        before = case.rows.settings()
        actions = iter(('visible_only', 1, ('page', 10), ('swap', 100), 'apply'))

        def prompt(page):
            if len(page.review) == 2:
                case.rows._snapshot().revoke(2)
            return next(actions)

        self.assertEqual(edit_order(case.editor, prompt), 'stale')
        self.assertEqual(case.reopen().rows.settings(), before)
