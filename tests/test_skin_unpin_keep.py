"""Keep a reviewed Home pin without hunting for it under another filter."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_unpin as unpin


class KeepReviewedPinTests(TestCase):
    def setUp(self):
        case = self.case = unpin.UnpinTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.pin(100)

    def test_correct_a_hidden_pin_across_filters_and_reopen(self):
        case = self.case
        source = case.rows._snapshot()
        before = case.rows.settings()
        with patch.object(source, 'preview') as preview, patch.object(source, '_pin_headers', wraps=source._pin_headers) as find:
            self.assertEqual(case.play(2, ('filter', 'Bay [99]'), 99, 'review', ('keep', 2), 'apply'), 'changed')
            preview.assert_not_called()
            self.assertLessEqual(find.call_count, 2)
        self.assertEqual(len(case.pages), 6)
        self.assertEqual([item[0] for item in case.pages[-1].items], [99])
        self.assertEqual(case.reopen().rows.settings(), before)
        case.editor.save()
        self.assertEqual(case.reopen().rows.settings(), tuple(pair for pair in before if pair[0].id != 99))

    def test_keep_last_restores_filtered_page_without_staging(self):
        case = self.case
        marker = case.rows.revision
        self.assertEqual(case.play(('filter', 'Mira'), ('page', 5), 98, 'review', ('keep', 98), None), 'cancelled')
        self.assertEqual(case.pages[-1], case.pages[2])
        self.assertIs(case.rows.revision, marker)

    def test_only_shown_rows_can_be_kept_and_review_must_restart(self):
        case = self.case
        start = (*range(1, 11), 'next', 11, 12, 'review')
        marker = case.rows.revision
        for tail in ((('keep', 11),), (('keep', True),), ('next', ('keep', 1)),
                     ('next', ('keep', 11), 'apply')):
            self.assertEqual(case.play(*start, *tail), 'cancelled')
            self.assertIs(case.rows.revision, marker)
        self.assertEqual(case.play(*start, 'next', ('keep', 11), 'next', 'apply'), 'changed')
        self.assertEqual([p.page for p in case.pages[-4:]], [1, 2, 1, 2])
        self.assertEqual(case.rows.settings()[0][0].id, 11)

    def test_correct_three_settings_before_one_save_and_open_only_selected_rows(self):
        from tools.skin_tabs import SkinTabs

        case = self.case
        tabs = SkinTabs(case.editor)
        tabs.press('left')
        tabs.press('down')
        source = case.rows._snapshot()
        before = case.rows.settings()
        with patch.object(source, 'preview', wraps=source.preview) as preview:
            display = iter(('clear', 1, 3, 'all', 'undo', 'apply'))
            self.assertEqual(tabs.press('select', prompt=lambda _: next(display)).state, 'changed')
            order = iter((3, 'first', 'last', 'undo', 'apply'))
            self.assertEqual(tabs.reorder(lambda _: next(order)), 'changed')
            remove = iter((3, 2, 'review', ('keep', 3), 'apply'))
            self.assertEqual(tabs.unpin(lambda _: next(remove)), 'changed')
            self.assertEqual(case.reopen().rows.settings(), before)
            self.assertTrue(tabs.save())
            preview.assert_not_called()
        restored = case.reopen()
        self.assertEqual(len(restored.rows.settings()), 99)
        self.assertEqual([row.id for row in restored.rows.home()], [3, 1])
        source = restored.rows._snapshot()
        with patch.object(source, 'preview', wraps=source.preview) as preview:
            window = SkinTabs(restored).press('down').window
            self.assertEqual([row.list_id for row in window.rows], [3, 1])
            self.assertEqual(preview.call_count, 2)
