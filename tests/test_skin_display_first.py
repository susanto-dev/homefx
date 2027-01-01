"""Cap a draft by checked pin count without opening or reselecting hidden rows."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_display_composition as composition
from tools.skin_view import home_window


class FirstCheckedTests(TestCase):
    def setUp(self):
        case = self.case = composition.CompositionTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        for key in (96, 84, 80, 60):
            case.editor.rows.hide(key)
        case.editor.save()

    def measure(self, editor, *actions):
        case = self.case
        case.open(editor)
        catalogue = editor.rows._snapshot()
        with (patch.object(catalogue, 'preview') as cards,
              patch.object(catalogue, '_pin_headers', wraps=catalogue._pin_headers) as headers):
            self.assertEqual(case.dialog(('composition', 'mixed'), *actions, 'apply'), 'changed')
            cards.assert_not_called()
            self.assertEqual(headers.call_count, 2)
        return len(case.pages), case.probes

    def test_cap_spans_pages_skips_hidden_exceptions_and_preserves_all_saved_pins(self):
        case = self.case
        before = case.visible(case.editor)
        expected = [key for key in before if key % 4 == 0][:12]
        prior = case.reopen()
        self.assertEqual(self.measure(prior, 'keep_matches', 'checked_only', ('page', 2),
                                      ('keep_through', expected[-1])), (6, 10))
        self.assertEqual(case.visible(prior), expected)
        self.assertEqual(self.measure(case.editor, ('keep_first_checked', 12)), (3, 7))
        self.assertEqual(case.pages[1].checked_matches, 20)
        review = case.pages[-1]
        self.assertEqual((review.selected, review.checked_matches, review.matches), (12, 12, 25))
        self.assertEqual(review.home_summary, 'Home opens with 4 titles in 2 rows · 10 more rows on demand')
        self.assertEqual(case.visible(case.editor), expected)
        self.assertEqual(case.visible(case.reopen()), before)
        self.assertTrue(case.tabs.save())
        restored = case.reopen()
        self.assertEqual(case.visible(restored), expected)
        self.assertEqual([row.id for row, _ in restored.rows.settings()], case.keys)

    def test_limit_one_combines_draft_edits_name_and_composition_without_resetting_artwork(self):
        case = self.case
        self.assertEqual(case.dialog(('filter', 'guest'), ('composition', 'mixed'), 100,
                                     ('artwork', 0), 'next', ('keep_first_checked', 1), 'apply'), 'changed')
        review = case.pages[-1]
        self.assertEqual((review.page, review.artwork_limit, review.selected), (2, 0, 1))
        self.assertEqual(review.home_summary, 'Home opens with 2 titles in 1 row')
        self.assertEqual(case.visible(case.editor), [92])
        window = home_window(case.editor.rows, 201)
        self.assertEqual([len(row.cards) for row in window.rows], [2])
        self.assertIsNone(window.next_id)

    def test_checked_review_clamps_page_and_counts_empty_pins_as_checked(self):
        case = self.case
        self.assertEqual(case.dialog('checked_only', ('page', 10), ('keep_first_checked', 2), 'apply'), 'changed')
        self.assertEqual([key for key, _, _ in case.pages[-1].items], [100, 99])
        self.assertEqual(case.pages[-1].page, 1)
        self.assertEqual(case.pages[-1].home_summary, 'Home opens with 2 titles in 1 row')

    def test_invalid_limits_empty_matches_and_back_discard_pending_changes(self):
        case = self.case
        revision = case.editor.rows.revision
        for limit in (True, 0, -1, 21, 1.0, '1'):
            self.assertEqual(case.dialog(('composition', 'mixed'), ('keep_first_checked', limit), 'apply'),
                             'cancelled')
        self.assertEqual(case.dialog('clear', ('keep_first_checked', 1), 'apply'), 'cancelled')
        self.assertEqual(case.dialog(('filter', 'missing'), ('keep_first_checked', 1), 'apply'), 'cancelled')
        self.assertEqual(case.dialog(('keep_first_checked', 1), 'back'), 'cancelled')
        self.assertIs(case.editor.rows.revision, revision)

    def test_withdrawal_after_limiting_cannot_apply_a_partial_layout(self):
        case = self.case
        before = case.visible(case.editor)
        counts = []

        def prompt(page):
            counts.append(page.selected)
            if page.selected == 1:
                case.editor.rows._snapshot().revoke(96)
                return 'apply'
            return ('keep_first_checked', 1)

        self.assertEqual(case.tabs.press('select', prompt=prompt).state, 'stale')
        self.assertEqual(counts, [95, 1])
        self.assertEqual(case.visible(case.reopen()), before)
