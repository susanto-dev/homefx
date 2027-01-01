"""Compare single and page selection through the Settings remote."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_unpin as unpin
from tools.skin_tabs import SkinTabs


class PageRemovalTests(TestCase):
    def setUp(self):
        case = self.case = unpin.UnpinTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.pin(100)
        self.tabs = SkinTabs(case.editor)
        self.tabs.press('left')
        self.tabs.press('down')

    def run_picker(self, *answers):
        self.pages = []
        replies = iter(answers)

        def respond(page):
            self.pages.append(page)
            return next(replies)

        return self.tabs.unpin(respond)

    def test_same_review_across_filters_without_loading_titles(self):
        case = self.case
        source = case.rows._snapshot()
        before = case.rows.settings()
        prefix = (1, ('filter', 'Mira'), ('page', 5))
        with patch.object(source, 'preview') as preview, patch.object(source, '_probe', wraps=source._probe) as probe:
            self.assertEqual(self.run_picker(*prefix, *range(82, 101, 2), 'review', 'next', None), 'cancelled')
            review = self.pages[-2:]
            self.assertEqual(len(self.pages), 16)
            calls = probe.call_count
            probe.reset_mock()
            self.assertEqual(self.run_picker(*prefix, 'check_page', 'review', 'next', None), 'cancelled')
            self.assertEqual(self.pages[-2:], review)
            self.assertEqual(len(self.pages), 7)
            self.assertEqual(calls - probe.call_count, 9)
            self.assertEqual(case.rows.settings(), before)
            self.assertEqual(self.run_picker(*prefix, 'check_page', 'review', 'next', 'apply'), 'changed')
            preview.assert_not_called()
        self.assertEqual(case.reopen().rows.settings(), before)
        self.assertTrue(self.tabs.save())
        reopened = case.reopen().rows
        removed = {1, *range(82, 101, 2)}
        self.assertEqual(reopened.settings(), tuple(pair for pair in before if pair[0].id not in removed))
        self.assertEqual(len(reopened.playlists()), 100)

    def test_clear_hidden_page_keeps_other_checks_and_allows_correction(self):
        case = self.case
        for key in range(3, 14):
            case.rows.hide(key)
        self.assertEqual(self.run_picker(1, 'hidden_only', 'check_page', 'next', 'check_page', 'check_page',
                                         'previous', 'clear_page', 'review', ('keep', 12), 'apply'), 'changed')
        self.assertEqual([item[0] for item in self.pages[-2].items], [1, 12, 13])
        self.assertEqual([item[0] for item in self.pages[-1].items], [1, 13])
        self.assertEqual(len(case.rows.settings()), 98)

    def test_no_batch_action_in_review_and_no_shortcut_to_apply(self):
        case = self.case
        marker = case.rows.revision
        for tail in ('apply', 'check_page', 'clear_page', None):
            self.assertEqual(self.run_picker('check_page', 'next', 11, 'review', tail), 'cancelled')
            self.assertIs(case.rows.revision, marker)
        self.assertEqual(self.run_picker(1, ('filter', 'absent'), 'check_page', 'review', 'apply'), 'cancelled')
        self.assertIs(case.rows.revision, marker)

    def test_withdrawal_outside_page_stops_review(self):
        case = self.case
        source = case.rows._snapshot()
        pages = []

        def withdraw(page):
            pages.append(page)
            source.revoke(100)
            return 'check_page'

        self.assertEqual(self.tabs.unpin(withdraw), 'stale')
        self.assertEqual(len(pages), 1)
        self.assertEqual(len(case.rows.settings()), 99)
