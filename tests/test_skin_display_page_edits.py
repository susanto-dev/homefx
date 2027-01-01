"""Bulk visibility changes apply only to the displayed Home pins."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_trim as trim


class DisplayPageEditTests(TestCase):
    def open(self):
        case = trim.TrimTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    def hide_last_page(self, *actions):
        case = self.open()
        catalogue = case.rows._snapshot()
        with (patch.object(catalogue, '_probe', wraps=catalogue._probe) as probe,
              patch.object(catalogue, '_pin_headers', wraps=catalogue._pin_headers) as headers,
              patch.object(catalogue, 'preview') as preview):
            self.assertEqual(case.dialog(('page', 10), *actions, 'apply'), 'changed')
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
            return case, len(case.pages), probe.call_count

    def test_last_ten_in_custom_order_can_be_hidden_in_one_edit_without_saving(self):
        manual, replies, checks = self.hide_last_page(*range(11, 1, -1))
        self.assertEqual((replies, checks), (12, 16))
        bulk, replies, checks = self.hide_last_page('hide_page')
        self.assertEqual((replies, checks), (3, 7))
        self.assertEqual(bulk.rows.settings(), manual.rows.settings())
        self.assertEqual(len(bulk.reopen().rows.home()), 99)
        self.assertTrue(bulk.tabs.save())
        restored = bulk.reopen()
        self.assertEqual([row.id for row in restored.rows.home()], [1, 100, *range(98, 11, -1)])
        self.assertEqual(len(restored.rows.settings()), 100)

    def test_show_only_the_short_filtered_tail_and_keep_artwork_and_hidden_exceptions(self):
        case = self.open()
        self.assertEqual(case.dialog('clear', ('filter', 'Queue 1'), ('composition', 'movies_only'),
                                     'next', ('artwork', 0), 'show_page', 'apply'), 'changed')
        last = case.pages[-1]
        self.assertEqual((last.page, last.matches, last.checked_matches, last.artwork_limit), (2, 12, 2, 0))
        self.assertEqual([row.id for row in case.rows.home()], [11, 10])

    def test_checked_review_refills_once_and_undo_restores_the_whole_edit(self):
        case = self.open()
        self.assertEqual(case.dialog('checked_only', 'hide_page', 'show_page', 'undo', 'apply'), 'unchanged')
        first, refilled, noop, restored = case.pages[1:]
        self.assertEqual((first.selected, refilled.selected), (99, 89))
        self.assertEqual(refilled, noop)
        self.assertTrue(refilled.can_undo)
        self.assertEqual(first, restored)
        self.assertFalse({key for key, *_ in first.items} & {key for key, *_ in refilled.items})

    def test_empty_results_and_back_discard_all_staged_changes(self):
        case = self.open()
        original = case.rows.settings()
        for action in ('show_page', 'hide_page'):
            self.assertEqual(case.dialog('clear', ('filter', 'Absent'), action, 'apply'), 'cancelled')
            self.assertEqual(case.dialog(action, 'back'), 'cancelled')
            self.assertEqual(case.rows.settings(), original)

    def test_withdrawal_during_edit_blocks_the_next_page_and_apply(self):
        case = self.open()
        displayed = []

        def change(page):
            displayed.append(page.page)
            case.rows._snapshot().revoke(99)
            return 'hide_page'

        self.assertEqual(case.tabs.press('select', prompt=change).state, 'stale')
        self.assertEqual(displayed, [1])
        self.assertEqual(len(case.reopen().rows.home()), 99)
