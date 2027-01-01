"""Return to a matching list without another range dialog or an implicit choice."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_header_jump as headers

from tools.skin_search_remote import SearchView


class ListReentryTests(TestCase):
    def setUp(self):
        case = self.case = headers.HeaderJumpTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.press = case.press
        self.press('right')
        self.press('down')
        self.remote = case.tabs.active
        self.remote.edit(401, 'Queue')
        self.card = self.remote.flush()

    def visit(self):
        self.assertEqual(self.remote.matching_lists().focus, 0)
        target = self.press('jump', prompt=Mock(side_effect=[9, 9]))
        self.assertEqual(self.press('select').preview.cards[0][1], 100)
        self.assertEqual(self.press('back'), target)
        self.assertEqual(self.press('back'), self.card)
        return target

    def test_reentry_only_restores_focus_and_rechecks_access(self):
        target = self.visit()
        self.case.probe.reset_mock()
        with patch('tools.skin_unified_search._trakt_page') as external:
            self.assertEqual(self.remote.matching_lists(), target)
            self.assertEqual(self.case.probe.call_count, 2)
            self.case.preview.assert_called_once()
            self.assertEqual(self.press('select').preview.cards[0][1], 100)
            external.assert_not_called()

    def test_earlier_withdrawal_moves_focus_by_id_and_missing_target_never_substitutes(self):
        self.visit()
        self.case.source.revoke(55)
        view = self.remote.matching_lists()
        self.assertEqual((view.page, view.focus), (10, 8))
        self.assertIn('Queue 100 ·', view.labels[8])
        self.press('back')
        self.case.source.revoke(100)
        self.assertEqual(self.remote.matching_lists(), SearchView('selection_lost'))
        self.assertEqual(self.press('select').state, 'input')
        self.case.preview.assert_called_once()

    def test_new_card_and_retyping_same_text_forget_list(self):
        self.visit()
        self.card = self.press('right')
        self.visit()
        self.remote.edit(401, 'Queue')
        self.remote.flush()
        self.assertEqual(self.remote.matching_lists().focus, 0)

    def test_miss_still_blocks_select_after_preview_back_and_allows_fresh_find(self):
        miss = self.remote.find_title('absent')
        self.remote.matching_lists()
        self.press('select')
        self.press('back')
        self.assertEqual(self.press('back'), miss)
        self.assertEqual(self.press('select'), miss)
        self.assertIsNone(self.remote.panel)
        self.assertTrue(self.remote.find_title('movie 50').matched)
        self.assertEqual(self.press('select').panel.title, 'Queue movie 50')

    def test_withdrawal_on_final_profile_probe_cannot_reopen_old_header(self):
        self.visit()
        self.case.probe.reset_mock()

        def revoke():
            if self.case.probe.call_count == 2:
                self.case.source.revoke(100)
            return self.case.scope

        self.case.probe.side_effect = revoke
        self.assertEqual(self.remote.matching_lists(), SearchView('selection_lost'))
        self.case.preview.assert_called_once()
