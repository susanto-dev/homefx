"""Redrawing the same Search card must not replace a matching-list target."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_list_reentry as lists
from tools.skin_search_remote import SearchView


class MatchingListRedrawTests(TestCase):
    def setUp(self):
        self.flow = flow = lists.ListReentryTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.last = flow.visit()

    def test_refresh_and_held_left_keep_the_same_header_without_another_jump(self):
        flow = self.flow
        with patch('tools.skin_unified_search._trakt_page') as external:
            self.assertEqual(flow.remote.flush(), flow.card)
            for _ in range(3):
                self.assertEqual(flow.press('left'), flow.card)
            flow.case.probe.reset_mock()
            self.assertEqual(flow.remote.matching_lists(), self.last)
            self.assertEqual(flow.case.probe.call_count, 2)
            flow.case.preview.assert_called_once()
            external.assert_not_called()

    def test_lost_header_after_refresh_cannot_select_first_list(self):
        flow = self.flow
        self.assertEqual(flow.remote.flush(), flow.card)
        flow.case.source.revoke(100)
        self.assertEqual(flow.remote.matching_lists(), SearchView('selection_lost'))
        self.assertEqual(flow.press('select').state, 'input')
        flow.case.preview.assert_called_once()

    def test_moving_away_and_back_starts_fresh_even_at_original_slot(self):
        flow = self.flow
        flow.press('right')
        self.assertEqual(flow.press('left'), flow.card)
        view = flow.remote.matching_lists()
        self.assertEqual((view.page, view.focus), (1, 0))
