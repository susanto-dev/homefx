"""Review sparse staged Home rows without paging through hidden pins."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_trim as trim


class CheckedRowsTests(TestCase):
    def setUp(self):
        self.case = trim.TrimTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.rows = self.case.rows
        for row in self.rows.home():
            if row.id not in (1, 80, 52, 12, 2):
                self.rows.hide(row.id)
        self.case.tabs.save()

    def test_limit_sparse_home_without_reintroducing_hidden_pins(self):
        catalogue = self.rows._snapshot()
        with (patch.object(catalogue, 'preview') as preview,
              patch.object(catalogue, '_pin_headers', wraps=catalogue._pin_headers) as headers):
            self.assertEqual(self.case.dialog('checked_only', ('keep_through', 12), 'apply'), 'changed')
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
        review = self.case.pages[1]
        self.assertTrue(review.checked_only and review.can_trim)
        self.assertEqual([key for key, _, _ in review.items], [1, 80, 52, 12, 2])
        self.assertEqual(self.case.pages[-1].matches, 4)
        self.assertEqual(len(self.case.reopen().rows.home()), 5)
        self.assertTrue(self.case.tabs.save())
        restored = self.case.reopen().rows
        self.assertEqual([row.id for row in restored.home()], [1, 80, 52, 12])
        self.assertEqual(len(restored.settings()), 100)

    def test_review_includes_pending_checks_and_clears_other_filters(self):
        self.assertEqual(self.case.dialog(100, ('filter', 'Queue 12'), ('composition', 'mixed'),
                                          'checked_only', 80, 'all_pins', 'apply'), 'changed')
        review, edited, full = self.case.pages[-3:]
        self.assertEqual((review.composition, review.matches, review.selected), ('all', 6, 6))
        self.assertEqual([key for key, _, _ in edited.items], [1, 100, 52, 12, 2])
        self.assertEqual((full.matches, full.selected, full.checked_only), (100, 5, False))

    def test_last_page_shrinks_and_cancel_preserves_saved_selection(self):
        self.assertEqual(self.case.dialog('all', 'checked_only', *(['next'] * 9),
                                          *range(11, 1, -1), 'clear', 'back'), 'cancelled')
        self.assertEqual(self.case.pages[-2].page, 9)
        self.assertEqual((self.case.pages[-1].items, self.case.pages[-1].page), ((), 1))
        self.assertEqual(len(self.rows.home()), 5)

    def test_hidden_choice_and_loss_cannot_apply(self):
        self.assertEqual(self.case.dialog('checked_only', ('keep_through', 99)), 'cancelled')

        def prompt(page):
            if page.checked_only:
                self.rows._snapshot().revoke(80)
                return 'apply'
            return 'checked_only'

        self.assertEqual(self.case.tabs.press('select', prompt=prompt).state, 'stale')
        self.assertEqual(len(self.case.reopen().rows.home()), 5)
