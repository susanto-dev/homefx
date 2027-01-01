"""Review the opening rows without losing the position in All pins."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_trim as trim


class DisplayReturnTests(TestCase):
    def setUp(self):
        self.case = trim.TrimTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.source = self.case.rows._snapshot()

    def test_review_distant_pin_then_correct_its_neighbor_before_saving(self):
        case = self.case
        with (patch.object(self.source, '_probe', wraps=self.source._probe) as profile,
              patch.object(self.source, '_pin_headers', wraps=self.source._pin_headers) as headers,
              patch.object(self.source, 'preview') as preview):
            self.assertEqual(case.dialog(('page', 10), 2, 'checked_only', 'all_pins', 3, 'apply'), 'changed')
            self.assertEqual([p.page for p in case.pages], [1, 10, 10, 1, 10, 10])
            self.assertEqual((len(case.pages), profile.call_count, headers.call_count), (6, 10, 2))
            preview.assert_not_called()
        self.assertEqual(len(case.reopen().rows.home()), 99)
        self.assertTrue(case.tabs.save())
        self.assertEqual({r.id for r, visible in case.reopen().rows.settings() if not visible}, {2, 3, 99})

    def test_filter_pages_and_empty_checks_do_not_overwrite_full_position(self):
        case = self.case
        self.assertEqual(case.dialog(('page', 9), ('filter', 'Queue 1'), ('page', 2), 'clear',
                                     'checked_only', ('artwork', 0), 'all_pins', 'undo', 'apply'), 'changed')
        self.assertEqual([p.page for p in case.pages], [1, 9, 1, 2, 2, 1, 1, 9, 9])
        self.assertEqual(case.pages[-1].selected, 99)
        self.assertEqual(case.pages[-1].artwork_limit, 0)
        self.assertEqual(case.dialog(('page', 10), 'checked_only', 'all_pins', 1), 'cancelled')
        self.assertEqual(case.pages[0].page, 1)
        self.assertEqual(len(case.rows.home()), 99)

    def test_lost_pin_blocks_return_before_labels_are_shown(self):
        replies = iter([('page', 10), 'checked_only', 'all_pins'])
        seen = []

        def answer(page):
            seen.append(page.page)
            if page.checked_only:
                self.source.revoke(2)
            return next(replies)

        self.assertEqual(self.case.tabs.press('select', prompt=answer).state, 'stale')
        self.assertEqual(seen, [1, 10, 1])
