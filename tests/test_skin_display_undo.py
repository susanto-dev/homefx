"""Correct the most recent visibility edit before Apply without rebuilding the draft."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_display_composition as composition


class DisplayUndoTests(TestCase):
    def setUp(self):
        case = self.case = composition.CompositionTests()
        case.setUp()
        self.addCleanup(case.doCleanups)

    def correction(self, editor, *, reopen):
        case = self.case
        case.open(editor)
        catalogue = editor.rows._snapshot()
        # Remove the first guest shelf and include the last despite its saved exception.
        draft = (('filter', 'guest'), ('composition', 'mixed'), 100, 'keep_matches',
                 ('artwork', 0), 'next', 4)
        replies = checks = 0
        with (patch.object(catalogue, 'preview') as previews,
              patch.object(catalogue, '_pin_headers', wraps=catalogue._pin_headers) as headers):
            if reopen:
                self.assertEqual(case.dialog(*draft, 'clear', 'back'), 'cancelled')
                replies, checks = len(case.pages), case.probes
                self.assertEqual(case.dialog(*draft, 'apply'), 'changed')
            else:
                self.assertEqual(case.dialog(*draft, 'clear', 'undo', 'apply'), 'changed')
                before, empty, restored = case.pages[-3:]
                self.assertEqual((empty.selected, empty.home_summary), (0, 'Home is empty'))
                self.assertTrue(empty.can_undo)
                self.assertEqual(restored, replace(before, can_undo=False))
                self.assertEqual((restored.page, restored.matches, restored.checked_matches), (2, 13, 12))
                self.assertEqual((restored.composition, restored.artwork_limit), ('mixed', 0))
            previews.assert_not_called()
            return replies + len(case.pages), checks + case.probes, headers.call_count

    def test_correct_clear_in_filtered_draft_then_save_separately(self):
        case = self.case
        original = case.visible(case.editor)
        prior = case.reopen()
        self.assertEqual(self.correction(prior, reopen=True), (17, 25, 4))
        self.assertEqual(self.correction(case.editor, reopen=False), (10, 14, 2))
        expected = list(range(92, 0, -8))
        self.assertEqual(case.visible(prior), expected)
        self.assertEqual(case.visible(case.editor), expected)
        self.assertEqual(case.visible(case.reopen()), original)
        self.assertTrue(case.tabs.save())
        restored = case.reopen()
        self.assertEqual(case.visible(restored), expected)
        self.assertEqual([row.id for row, _ in restored.rows.settings()], case.keys)
        case.open(restored)
        self.assertEqual(case.dialog('apply'), 'unchanged')
        self.assertFalse(case.pages[0].can_undo)
        self.assertEqual(case.pages[0].artwork_limit, 20)

    def test_checked_review_clamps_after_undo_and_keeps_artwork_and_earlier_edit(self):
        case = self.case
        self.assertEqual(case.dialog(('keep_first_checked', 2), 'all', 'checked_only', ('page', 10),
                                     ('artwork', 1), 'undo', 'apply'), 'changed')
        final = case.pages[-1]
        self.assertTrue(final.checked_only)
        self.assertFalse(final.can_undo)
        self.assertEqual((final.page, final.matches, final.artwork_limit), (1, 2, 1))
        self.assertEqual(case.visible(case.editor), [100, 99])

    def test_noop_and_navigation_leave_exactly_one_undo_until_next_edit(self):
        case = self.case
        self.assertEqual(case.dialog(100, 'clear', 'clear', ('filter', 'Guest'), 'next',
                                     'undo', 'all_pins', 99, 'undo', 'apply'), 'changed')
        self.assertEqual([page.can_undo for page in case.pages],
                         [False, True, True, True, True, True, False, False, True, False])
        self.assertEqual(case.pages[6].page, 2)
        self.assertEqual(case.visible(case.editor), [key for key in case.keys if key not in (100, 4)])

    def test_undo_of_all_bulk_commands_restores_hidden_exceptions_without_a_revision(self):
        case = self.case
        revision = case.editor.rows.revision
        for action in ('only_matches', 'show_matches', 'hide_matches', 'keep_matches'):
            with self.subTest(action=action):
                self.assertEqual(case.dialog(('composition', 'mixed'), action, 'undo', 'apply'), 'unchanged')
                self.assertEqual(case.pages[-1], case.pages[1])
                self.assertIs(case.editor.rows.revision, revision)
        self.assertEqual(case.dialog(('keep_through', 96), 'undo', 'apply'), 'unchanged')
        self.assertIs(case.editor.rows.revision, revision)

    def test_withdrawal_during_undo_cannot_redraw_or_apply_the_earlier_draft(self):
        case = self.case
        original = case.visible(case.editor)
        shown = []

        def prompt(page):
            shown.append(page.selected)
            if page.can_undo:
                case.editor.rows._snapshot().revoke(100)
                return 'undo'
            return 'clear'

        self.assertEqual(case.tabs.press('select', prompt=prompt).state, 'stale')
        self.assertEqual(shown, [99, 0])
        self.assertEqual(case.visible(case.reopen()), original)
