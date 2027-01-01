"""Return to the filtered pin page after checking the opening layout."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_trim as trim


class DisplayFilterReturnTests(TestCase):
    def setUp(self):
        self.case = trim.TrimTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.source = self.case.rows._snapshot()
        self.filters = (('filter', 'Queue 1'), ('composition', 'movies_only'), ('page', 2))

    def test_review_then_correct_last_page_without_retyping_or_resetting_checks(self):
        case = self.case
        with (patch.object(self.source, '_probe', wraps=self.source._probe) as probe,
              patch.object(self.source, 'preview') as preview):
            self.assertEqual(case.dialog(*self.filters, 'checked_only', 1, 'return_filter', 10, 'apply'), 'changed')
            self.assertEqual((len(case.pages), probe.call_count), (8, 12))
            preview.assert_not_called()
        self.assertTrue(case.pages[5].can_return_filter)
        restored = case.pages[6]
        self.assertFalse(restored.can_return_filter)
        self.assertEqual(restored.items, case.pages[3].items)
        self.assertEqual((restored.page, restored.matches, restored.checked_matches, restored.composition),
                         (2, 12, 11, 'movies_only'))
        self.assertTrue(case.tabs.save())
        self.assertEqual({r.id for r, visible in case.reopen().rows.settings() if not visible}, {1, 10, 99})

    def test_all_pins_new_filter_and_cancel_forget_the_return(self):
        case = self.case
        for action in ('all_pins', ('filter', 'Queue 2'), 'back'):
            self.assertEqual(case.dialog(*self.filters, 'checked_only', 1, action, 'return_filter', 'apply'),
                             'cancelled')
            self.assertFalse(case.pages[0].can_return_filter)
            self.assertEqual(len(case.rows.home()), 99)
        self.assertEqual(case.dialog('return_filter', 'apply'), 'cancelled')

    def test_loss_before_return_never_renders_the_previous_page(self):
        replies = iter((*self.filters, 'checked_only', 'return_filter'))
        seen = []

        def answer(page):
            seen.append(page.page)
            if page.can_return_filter:
                self.source.revoke(99)
            return next(replies)

        self.assertEqual(self.case.tabs.press('select', prompt=answer).state, 'stale')
        self.assertEqual(seen, [1, 1, 1, 2, 1])
