"""Locate a second Home pin by label while keeping the first pin selected."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_order as order
from tools.skin_order import edit_order
from tools.skin_tabs import SkinTabs


class OrderTargetTests(TestCase):
    def setUp(self):
        self.case = order.OrderTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.pin(100)  # Only pin 2 is hidden.

    def exchange(self, *navigation):
        editor = self.case.reopen()
        tabs = SkinTabs(editor)
        tabs.press('left')
        tabs.press('down')
        source = editor.rows._snapshot()
        prompt = Mock(side_effect=['visible_only', 1, *navigation, ('swap', 100), 'apply'])
        with (patch.object(source, '_probe', wraps=source._probe) as probes,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers,
              patch.object(source, 'preview') as previews):
            self.assertEqual(tabs.reorder(prompt), 'changed')
            self.assertEqual((headers.call_count, previews.call_count), (2, 0))
        pages = [call.args[0] for call in prompt.call_args_list]
        return tabs, editor.rows.settings(), pages, probes.call_count

    def test_name_reaches_the_same_review_without_knowing_the_destination_page(self):
        before = self.case.rows.settings()
        _, walked, steps, checks = self.exchange(*(['next'] * 9))
        _, jumped, direct, direct_checks = self.exchange(('page', 10))
        tabs, result, pages, probes = self.exchange(('filter', '  HARBOR [100] '))
        self.assertEqual((len(steps), checks, len(pages), probes), (13, 17, 5, 9))
        self.assertEqual((len(direct), direct_checks), (len(pages), probes))
        self.assertEqual(result, jumped)
        self.assertEqual(pages[3].items, ((100, 'Harbor (100) · Mira · Public', True, 99),))
        self.assertEqual(pages[3].review, (pages[1].items[0],))
        self.assertEqual(pages[-1], steps[-1])
        self.assertEqual((pages[-1].page, pages[-1].matches), (10, 99))
        self.assertEqual(result, walked)
        self.assertEqual(result, before[-1:] + before[1:-1] + before[:1])
        self.assertEqual(self.case.reopen().rows.settings(), before)
        self.assertTrue(tabs.save())
        self.assertEqual(self.case.reopen().rows.settings(), result)

    def test_creator_pages_follow_the_draft_and_misses_keep_the_selected_pin(self):
        case = self.case
        self.assertEqual(case.play('visible_only', 1, ('filter', 'missing'), ('filter', 'mira'),
                                   ('page', 5), ('swap', 100), ('filter', 'Mira'),
                                   ('position', 62), 'apply'), 'changed')
        self.assertEqual((case.pages[3].items, case.pages[3].selected), ((), 1))
        self.assertEqual((case.pages[5].matches, case.pages[5].items[-1][0]), (49, 100))
        self.assertEqual(case.pages[7].items[0][-1], 1)
        self.assertEqual(case.pages[7].review, case.pages[6].review)
        self.assertEqual((case.pages[8].matches, case.pages[8].page, case.pages[8].items[1][0]), (99, 7, 1))

    def test_invalid_offscreen_hidden_or_cancelled_target_discards_previous_move(self):
        case = self.case
        marker = case.rows.revision
        for steps in ((('filter', 'x\n'),), (('filter', 'Mira'), ('swap', 100)),
                      (('filter', 'Harbor [2]'), ('swap', 2)), (('filter', 'Mira'), ('swap', 4), 'back')):
            with self.subTest(steps=steps):
                self.assertEqual(case.play('visible_only', 1, 'last', *steps, 'apply'), 'cancelled')
                self.assertIs(case.rows.revision, marker)

    def test_withdrawal_during_filter_stops_before_showing_a_destination(self):
        case = self.case
        replies = iter((1, ('filter', 'Mira')))
        pages = []

        def prompt(page):
            pages.append(page)
            if page.selected:
                case.rows._snapshot().revoke(2)
            return next(replies)

        self.assertEqual(edit_order(case.editor, prompt), 'stale')
        self.assertEqual(len(pages), 2)
