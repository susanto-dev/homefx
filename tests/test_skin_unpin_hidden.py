"""Locate hidden Home pins without paging through every visible list."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_unpin as unpin


class HiddenPinTests(TestCase):
    def setUp(self):
        self.case = case = unpin.UnpinTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.pin(100)
        case.rows.hide(99)
        case.editor.save()

    def test_compare_sequential_review_with_hidden_scope_and_reopen(self):
        case = self.case
        home = case.rows.home()
        self.assertEqual(case.play(2, *(['next'] * 9), 99, 'review', None), 'cancelled')
        self.assertEqual(len(case.pages), 13)
        review = case.pages[-1]
        catalogue = case.rows._snapshot()
        with (patch.object(catalogue, 'preview', side_effect=AssertionError),
              patch.object(case.rows, 'settings', wraps=case.rows.settings) as headers):
            self.assertEqual(case.play('hidden_only', 2, 99, 'review', 'apply'), 'changed')
        self.assertEqual(len(case.pages), 5)
        self.assertEqual(headers.call_count, 2)
        self.assertEqual(case.pages[-1], review)
        self.assertEqual(len(case.reopen().rows.settings()), 100)
        case.editor.save()
        reopened = case.reopen().rows
        self.assertEqual(reopened.home(), home)
        self.assertEqual(len(reopened.settings()), 98)
        self.assertEqual(len(reopened.playlists()), 100)

    def test_review_includes_visible_check_and_edit_restores_filtered_hidden_page(self):
        case = self.case
        self.assertEqual(case.play(1, ('filter', 'Mira'), 'hidden_only', 2, 'review', 'edit',
                                   'all_pins', 'review', None), 'cancelled')
        self.assertEqual(case.pages[3].matches, 1)
        self.assertTrue(case.pages[3].hidden_only)
        self.assertFalse(case.pages[5].hidden_only)
        self.assertEqual([item[0] for item in case.pages[5].items], [1, 2])
        self.assertEqual(case.pages[4], case.pages[6])
        self.assertEqual(case.pages[7].matches, 50)
        self.assertEqual(len(case.rows.settings()), 100)

    def test_no_implicit_checks_or_filter_changes_during_review(self):
        case = self.case
        for actions in [('hidden_only', 'review'), ('hidden_only', 1), (2, 'review', 'hidden_only'),
                        ('hidden_only', ('filter', 'absent'), 2)]:
            self.assertEqual(case.play(*actions), 'cancelled')
            self.assertEqual(len(case.rows.settings()), 100)
