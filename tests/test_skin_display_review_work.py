"""Keep Display summaries current while moving across a large staged layout."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_trim as trim

from tools import skin_visibility as display


class ReviewWorkTests(TestCase):
    def setUp(self):
        case = self.case = trim.TrimTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.catalogue = case.rows._snapshot()
        self.summary = self.enterContext(patch.object(display, '_home_summary', wraps=display._home_summary))
        self.preview = self.enterContext(patch.object(self.catalogue, 'preview'))

    def test_long_review_reuses_one_summary_but_checks_access_on_every_reply(self):
        actions = ('checked_only', *['next'] * 9, *['previous'] * 9, ('filter', 'Queue'),
                   *['next'] * 9, ('artwork', 0), 'back')
        with patch.object(self.catalogue, '_probe', wraps=self.catalogue._probe) as probe:
            self.assertEqual(self.case.dialog(*actions), 'cancelled')
            self.assertEqual((len(self.case.pages), probe.call_count), (31, 35))
        self.summary.assert_called_once()
        self.assertEqual(self.case.pages[-1].artwork_limit, 0)
        self.assertEqual({p.checked_matches for p in self.case.pages}, {99})
        self.preview.assert_not_called()

    def test_toggle_filter_undo_and_trim_recompute_the_correct_counts(self):
        case = self.case
        self.assertEqual(case.dialog('checked_only', ('page', 10), 2, ('filter', 'Queue 2'),
                                     'undo', ('filter', 'Queue 99'), 'checked_only',
                                     ('keep_first_checked', 2), 'apply'), 'changed')
        pages = case.pages
        self.assertEqual(pages[3].matches, 98)
        self.assertEqual([p.checked_matches for p in pages[4:7]], [10, 11, 0])
        self.assertEqual((pages[7].matches, pages[7].selected), (99, 99))
        self.assertEqual([p[0] for p in pages[-1].items], [1, 100])
        self.assertEqual(pages[-1].home_summary, 'Home opens with 2 titles in 2 rows')
        self.assertEqual(self.summary.call_count, 4)
        self.assertEqual(len(case.reopen().rows.home()), 99)
        self.preview.assert_not_called()

    def test_withdrawal_of_a_hidden_pin_still_stops_review_before_next_page(self):
        pages = []

        def answer(view):
            pages.append(view)
            if len(pages) == 2:
                self.catalogue.revoke(99)
            return 'next'

        self.assertEqual(self.case.tabs.press('select', prompt=answer).state, 'stale')
        self.assertEqual(len(pages), 2)
        self.summary.assert_called_once()
        self.preview.assert_not_called()
