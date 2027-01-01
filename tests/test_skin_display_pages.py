"""Direct Settings pages address only the currently displayed pin order."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_trim as trim


class DisplayPageTests(TestCase):
    def setUp(self):
        self.case = trim.TrimTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs
        self.rows = self.case.rows

    def test_page_ten_stages_visibility_with_three_replies_and_no_previews(self):
        source = self.rows._snapshot()
        with (patch.object(source, 'preview') as preview,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers):
            self.assertEqual(self.case.dialog(('page', 10), 2, 'apply'), 'changed')
            self.assertEqual([p.page for p in self.case.pages], [1, 10, 10])
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
        self.assertEqual(len(self.case.reopen().rows.home()), 99)
        self.assertTrue(self.tabs.save())
        saved = self.case.reopen().rows
        self.assertEqual(len(saved.settings()), 100)
        self.assertEqual({2, 99}, {row.id for row, visible in saved.settings() if not visible})

    def test_filtered_page_and_checked_only_use_their_own_positions(self):
        self.assertEqual(self.case.dialog(('filter', 'Queue 1'), ('page', 2), 'apply'), 'unchanged')
        self.assertEqual([i[0] for i in self.case.pages[-1].items], [11, 10])
        self.assertEqual(self.case.dialog('checked_only', ('page', 10), ('keep_through', 3), 'apply'), 'changed')
        self.assertEqual(len(self.case.pages[2].items), 9)
        self.assertEqual(self.case.pages[-1].selected, 98)

    def test_visible_only_move_keeps_hidden_pin_in_place(self):
        prompt = Mock(side_effect=['visible_only', ('page', 10), 2, 'first', 'apply'])
        self.assertEqual(self.tabs.reorder(prompt), 'changed')
        self.assertEqual([call.args[0].page for call in prompt.call_args_list], [1, 1, 10, 10, 1])
        self.assertEqual([(p.id, v) for p, v in self.rows.settings()[:3]], [(2, True), (1, True), (99, False)])

    def test_unpin_review_can_return_to_page_ten_but_must_visit_all_checked_pages(self):
        steps = [1, ('page', 10), *range(2, 12), 'review']
        self.assertEqual(self.tabs.unpin(Mock(side_effect=steps + [('page', 2), 'apply'])), 'cancelled')
        self.assertEqual(len(self.rows.settings()), 100)
        prompt = Mock(side_effect=steps + ['edit', 'review', 'next', 'apply'])
        self.assertEqual(self.tabs.unpin(prompt), 'changed')
        self.assertEqual([(call.args[0].page, call.args[0].reviewing)
                          for call in prompt.call_args_list[-4:]], [(1, True), (10, False), (1, True), (2, True)])
        self.assertEqual(len(self.rows.settings()), 89)

    def test_invalid_page_offscreen_choice_and_back_discard_pending_edits(self):
        for target in (True, 0, 11, 1.0, '2'):
            self.assertEqual(self.case.dialog('clear', ('page', target), 'apply'), 'cancelled')
        self.assertEqual(self.case.dialog(('filter', 'Queue 1'), ('page', 3), 'apply'), 'cancelled')
        self.assertEqual(self.case.dialog(('page', 10), 1, 'apply'), 'cancelled')
        self.assertEqual(self.tabs.reorder(Mock(side_effect=[('page', 10), 2, 'first', 'back'])), 'cancelled')
        self.assertEqual(len(self.rows.home()), 99)
        self.assertEqual(self.rows.home()[0].id, 1)
