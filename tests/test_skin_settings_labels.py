"""Budget label work for a single offline Settings visit."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_order as order
from tools import skin_view
from tools.skin_order import edit_order
from tools.skin_unpin import edit_unpin
from tools.skin_visibility import edit_visible


class SettingsLabelTests(TestCase):
    def setUp(self):
        self.case = order.OrderTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.pin(100)
        self.editor = self.case.editor

    def visit(self, action, replies, expected):
        pages = []
        answers = iter(replies)

        def prompt(page):
            pages.append(page)
            return next(answers)

        source = self.editor.rows._snapshot()
        with patch.object(skin_view, '_pin_label', wraps=skin_view._pin_label) as label, \
                patch.object(source, 'preview') as preview:
            self.assertEqual(action(self.editor, prompt), 'cancelled')
            preview.assert_not_called()
            self.assertEqual(label.call_count, expected)
        return pages

    def test_open_and_revisit_only_format_displayed_rows_per_dialog(self):
        for action in (edit_order, edit_visible, edit_unpin):
            with self.subTest(action=action):
                first, = self.visit(action, [None], 10)
                pages = self.visit(action, [('page', 10), 'previous', 'next', None], 30)
                self.assertEqual(first.items, pages[0].items)
                self.assertEqual(pages[1].items, pages[-1].items)
                self.assertEqual(pages[1].items[8][:2], (99, 'Harbor (99) · viewer · Private'))

    def test_filter_can_match_beyond_page_and_reuses_escaped_names(self):
        for action in (edit_order, edit_visible, edit_unpin):
            with self.subTest(action=action):
                pages = self.visit(action, [('filter', 'Harbor [99]'), ('filter', 'Mira'), None], 100)
                self.assertEqual(pages[1].items[0][0], 99)
                self.assertEqual(pages[2].matches, 50)

    def test_hidden_and_composition_scopes_need_no_text_search(self):
        self.case.rows.hide(80)
        pages = self.visit(edit_unpin, ['hidden_only', None], 11)
        self.assertEqual([item[0] for item in pages[-1].items], [2, 80])
        self.visit(edit_visible, [('composition', 'series_only'), ('composition', 'all'), None], 10)
