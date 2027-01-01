"""Move filtered pins together while keeping both groups in draft order."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_order as order
from tools.skin_order import edit_order
from tools.skin_tabs import SkinTabs


class GroupOrderTests(TestCase):
    def setUp(self):
        case = self.case = order.OrderTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.pin(100)  # Pin 2 is hidden.

    def measure(self, *actions):
        editor = self.case.reopen()
        tabs = SkinTabs(editor)
        tabs.press('left')
        tabs.press('down')
        source = editor.rows._snapshot()
        prompt = Mock(side_effect=['visible_only', *actions, 'apply'])
        with (patch.object(source, '_probe', wraps=source._probe) as probes,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers,
              patch.object(source, 'preview') as preview):
            self.assertEqual(tabs.reorder(prompt), 'changed')
            self.assertEqual((headers.call_count, preview.call_count), (2, 0))
        pages = [call.args[0] for call in prompt.call_args_list]
        return tabs, editor.rows.settings(), pages, probes.call_count

    def test_promote_creator_in_one_review_and_save_without_moving_hidden_slots(self):
        before = self.case.rows.settings()
        # Each individual move ends on its destination page. Later pins
        # retain their original positions until they are picked.
        single = []
        page = 1
        for position, key in enumerate(range(4, 101, 2), 1):
            if single:
                single.append('another')
            target = (key - 2) // 10 + 1
            if page != target:
                single.append(('page', target))
            single.extend((key, ('position', position)))
            page = (position - 1) // 10 + 1
        _, manual, prompts, checks = self.measure(*single)
        tabs, grouped, pages, probes = self.measure(('filter', ' MIRA '), 'matches_first')
        self.assertEqual((len(prompts), checks, len(pages), probes), (193, 197, 4, 8))
        self.assertEqual(grouped, manual)
        self.assertEqual(grouped[1], before[1])
        self.assertEqual([row.id for row, visible in grouped if visible],
                         [*range(4, 101, 2), *range(1, 100, 2)])
        self.assertTrue(pages[2].can_group)
        self.assertEqual((pages[3].leading_matches, pages[3].matches), (49, 99))
        self.assertEqual([item[0] for item in pages[3].items], list(range(4, 24, 2)))
        self.assertEqual(self.case.reopen().rows.settings(), before)
        self.assertTrue(tabs.save())
        self.assertEqual(self.case.reopen().rows.settings(), grouped)

    def test_review_across_boundary_honours_previous_moves_and_later_edits(self):
        case = self.case
        self.assertEqual(case.play(6, 'first', 'another', ('filter', 'Mira'), ('page', 5),
                                   'matches_first', ('page', 6), 'another', 1, 'last', 'apply'), 'changed')
        self.assertEqual([item[0] for item in case.pages[6].items[:3]], [6, 2, 4])
        self.assertFalse(case.pages[6].items[1][2])
        self.assertEqual(case.pages[7].leading_matches, 50)
        self.assertEqual(case.pages[7].items[0][0], 1)
        self.assertEqual(case.pages[8].leading_matches, 0)
        self.assertEqual([row.id for row, _ in case.rows.settings()][-2:], [99, 1])

    def test_no_subset_or_cancelled_review_discards_the_entire_draft(self):
        case = self.case
        marker = case.rows.revision
        for query in ('', 'unknown', 'Harbor', 'Mira'):
            with self.subTest(query=query):
                self.assertEqual(case.play(8, 'first', 'another', ('filter', query), 'matches_first',
                                           'back'), 'cancelled')
                self.assertEqual(case.pages[4].can_group, query == 'Mira')
                self.assertEqual(len(case.pages), 6 if query == 'Mira' else 5)
                self.assertIs(case.rows.revision, marker)

    def test_hidden_withdrawal_during_review_blocks_apply(self):
        case = self.case
        before = case.rows.settings()
        replies = iter(('visible_only', ('filter', 'Mira'), 'matches_first', 'apply'))

        def prompt(page):
            if page.leading_matches:
                case.rows._snapshot().revoke(2)
            return next(replies)

        self.assertEqual(edit_order(case.editor, prompt), 'stale')
        self.assertEqual(case.reopen().rows.settings(), before)
