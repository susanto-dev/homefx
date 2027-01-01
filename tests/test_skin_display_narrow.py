"""Keep matching Home checks without reopening individually hidden rows."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_display_composition as composition


class NarrowDisplayTests(TestCase):
    def setUp(self):
        self.case = composition.CompositionTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def measure(self, editor, *replies):
        case = self.case
        case.open(editor)
        source = editor.rows._snapshot()
        with (patch.object(source, 'preview') as preview,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers):
            self.assertEqual(case.dialog(('composition', 'mixed'), *replies, 'apply'), 'changed')
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
        return len(case.pages), case.probes

    def test_narrow_across_three_pages_preserves_nine_hidden_exceptions_and_saved_order(self):
        case = self.case
        # Mixed pins descend from 100 to 4 in steps of four. Pin 4 is already hidden.
        for key in (96, 88, 68, 60, 48, 40, 28, 20):
            case.editor.rows.hide(key)
        case.editor.save()
        before = case.visible(case.editor)
        expected = [key for key in before if key % 4 == 0]
        prior = case.reopen()
        self.assertEqual(self.measure(prior, 'only_matches', 96, 88, 68, 'next', 60, 48, 40, 28,
                                      'next', 20, 4), (14, 18))
        self.assertEqual(case.visible(prior), expected)
        self.assertEqual(self.measure(case.editor, 'keep_matches'), (3, 7))
        filtered, review = case.pages[1:]
        self.assertEqual((filtered.selected, filtered.matches, filtered.checked_matches), (91, 25, 16))
        self.assertEqual((review.selected, review.matches, review.checked_matches), (16, 25, 16))
        self.assertEqual(review.home_summary, 'Home opens with 4 titles in 2 rows · 14 more rows on demand')
        self.assertEqual(case.visible(case.editor), expected)
        self.assertEqual(case.visible(case.reopen()), before)
        self.assertTrue(case.tabs.save())
        restored = case.reopen()
        self.assertEqual(case.visible(restored), expected)
        self.assertEqual([row.id for row, _ in restored.rows.settings()], case.keys)

    def test_keep_uses_draft_checks_and_combined_filters_from_a_later_page(self):
        case = self.case
        self.assertEqual(case.dialog(('filter', 'guest'), ('composition', 'mixed'), 100, 'next',
                                     4, 'keep_matches', 'checked_only', 'apply'), 'changed')
        self.assertEqual([page.checked_matches for page in case.pages[2:]], [12, 11, 11, 12, 12, 12])
        self.assertEqual((case.pages[6].page, case.pages[6].selected), (2, 12))
        self.assertEqual(case.visible(case.editor), list(range(92, 0, -8)))

    def test_empty_filter_miss_or_back_cannot_commit_a_partial_selection(self):
        case = self.case
        revision = case.editor.rows.revision
        for steps in ((), (('filter', 'missing'),), (('filter', '   '),)):
            with self.subTest(steps=steps):
                self.assertEqual(case.dialog(100, *steps, 'keep_matches', 'apply'), 'cancelled')
                self.assertIs(case.editor.rows.revision, revision)
        self.assertEqual(case.dialog(100, ('filter', 'guest'), 'keep_matches', 'back'), 'cancelled')
        self.assertIs(case.editor.rows.revision, revision)
