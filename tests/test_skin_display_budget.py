"""Adjust Home visibility and artwork in a single remote review."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_trim as trim
from tools.skin_tabs import SkinTabs


class DisplayBudgetTests(TestCase):
    def setUp(self):
        self.case = trim.TrimTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs
        self.dialog = self.case.dialog

    def test_one_review_tames_both_rows_and_reads_without_saving_the_cap(self):
        catalogue = self.case.rows._snapshot()
        with (patch.object(catalogue, 'preview') as preview,
              patch.object(catalogue, '_pin_headers', wraps=catalogue._pin_headers) as headers):
            self.assertEqual(self.dialog(('keep_through', 98), ('artwork', 0), 'apply'), 'changed')
            self.assertEqual([(p.selected, p.artwork_limit) for p in self.case.pages],
                             [(99, 20), (3, 20), (3, 0)])
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
        self.assertTrue(self.tabs.save())
        self.tabs.press('back')
        self.tabs.press('right')
        view = self.tabs.press('down')
        calls = []
        result = self.tabs.artwork(view, first=0, count=5, read=lambda *args: calls.append(args),
                                   cancelled=lambda: False, featured=True)
        self.assertEqual(result.row.featured, ('Night', 'Movie', None))
        self.assertFalse(calls)
        reopened = self.case.reopen()
        self.assertEqual(len(reopened.rows.home()), 3)
        fresh = SkinTabs(reopened)
        fresh.press('left')
        fresh.press('down')
        pages = []
        fresh.press('select', prompt=pages.append)
        self.assertEqual(pages[0].artwork_limit, 20)

    def test_artwork_only_keeps_filtered_page_and_pin_revision(self):
        before = self.case.rows.revision
        self.assertEqual(self.dialog(('filter', 'Queue'), 'next', ('artwork', 1), 'apply'), 'changed')
        self.assertEqual(self.case.pages[-1].page, 2)
        self.assertEqual(self.case.pages[-1].items, self.case.pages[-2].items)
        self.assertIs(self.case.rows.revision, before)
        self.assertEqual(self.dialog(('artwork', 1), 'apply'), 'unchanged')
        self.assertEqual(self.case.pages[0].artwork_limit, 1)

    def test_back_invalid_input_and_revocation_discard_both_edits(self):
        for reply in (None, 'back', ('artwork', True), ('artwork', -1), ('artwork', 21)):
            self.assertEqual(self.dialog('clear', ('artwork', 0), reply, 'apply'), 'cancelled')

        self.assertEqual(self.dialog('apply'), 'unchanged')
        self.assertEqual((self.case.pages[0].selected, self.case.pages[0].artwork_limit), (99, 20))

        def withdraw(page):
            if page.artwork_limit == 20:
                return ('artwork', 1)
            self.case.scope = ('other', 2)
            return 'apply'

        self.assertEqual(self.tabs.press('select', prompt=withdraw).state, 'stale')
        self.case.scope = ('viewer', 1)
        self.assertEqual(self.dialog('apply'), 'stale')
        self.assertEqual(self.tabs._artwork_limit, 20)
        self.assertEqual(len(self.case.reopen().rows.home()), 99)
