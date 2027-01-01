"""Use Up to leave Search through the same tab edge as the layout."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_tabs as tabs
from tools.skin_playlists import Title
from tools.skin_tabs import TabView


class SearchTabReturnTests(TestCase):
    def setUp(self):
        case = tabs.TabTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.press('right', 'right', 'down')
        self.tabs, self.probe = case.tabs, case.probe
        self.search = self.tabs.active
        self.press = self.tabs.press

    def test_up_discards_queued_input_without_flushing_or_reopening_it(self):
        self.search.edit(401, 'Night')
        self.assertEqual(self.press('up'), TabView('tab', 103))
        self.assertIsNone(self.tabs.active)
        self.assertEqual(self.search.flush().state, 'closed')
        self.assertEqual(self.press('down'), TabView('input', 103))
        self.assertEqual(self.tabs.active.flush().state, 'input')
        self.probe.assert_not_called()

    def test_up_from_each_filter_closes_without_another_read(self):
        for control in (401, 402, 403):
            with self.subTest(control=control):
                remote = self.tabs.active
                remote.edit(control, 'Night')
                remote.flush()
                self.assertEqual(self.press('up').state, 'filter')
                self.probe.reset_mock()
                with patch('tools.skin_unified_search._trakt_page') as scan:
                    self.assertEqual(self.press('up'), TabView('tab', 103))
                    self.assertEqual(self.press('left'), TabView('tab', 102))
                    scan.assert_not_called()
                self.probe.assert_not_called()
                self.press('right')
                self.press('down')

    def test_explicit_result_filter_exits_in_one_press_and_forgets_response(self):
        self.search.edit(401, 'Night')
        self.search.flush()
        self.press('down')
        read = Mock(return_value=(Title('movie', 888, 'Night Watch'),))
        self.assertEqual(self.search.search_trakt(read=read, cancelled=lambda: False).source, 'trakt')
        self.assertEqual(self.press('up').state, 'filter')
        self.probe.reset_mock()
        self.assertEqual(self.press('up'), TabView('tab', 103))
        self.assertIsNone(self.search.lookup_wait_ns)
        self.assertEqual(self.search.flush().state, 'closed')
        read.assert_called_once()
        self.probe.assert_not_called()

    def test_nested_up_cannot_retire_a_search_during_a_profile_check(self):
        def current():
            self.assertEqual(self.press('up').state, 'busy')
            return 'viewer', 4

        self.probe.side_effect = current
        self.search.edit(401, 'Night')
        self.assertEqual(self.search.flush().state, 'card')
        self.assertIs(self.tabs.active, self.search)

    def test_up_in_list_results_returns_to_titles_before_the_tab(self):
        self.search.edit(401, 'List')
        self.search.flush()
        self.assertEqual(self.press('up').state, 'filter')
        self.assertEqual(self.search.matching_lists().state, 'list')
        self.assertEqual(self.press('up').state, 'filter')
        self.assertIs(self.tabs.active, self.search)
        self.assertEqual(self.press('up'), TabView('tab', 103))

    def test_empty_list_overlay_and_details_do_not_skip_their_parent(self):
        self.search.edit(401, 'Night')
        self.search.flush()
        self.assertEqual(self.press('up').state, 'filter')
        self.assertEqual(self.search.matching_lists().state, 'empty_lists')
        self.assertEqual(self.press('up').state, 'filter')
        self.assertEqual(self.press('down').state, 'card')
        self.assertEqual(self.press('select').state, 'details')
        self.assertEqual(self.press('up').state, 'details')
        self.assertEqual(self.press('back').state, 'card')
        self.assertEqual(self.press('up').state, 'filter')
        self.assertEqual(self.press('up'), TabView('tab', 103))

    def test_back_from_explicit_filter_keeps_local_action_and_card(self):
        self.search.edit(401, 'Night')
        self.search.flush()
        original = self.press('right')
        action = self.press('down')
        self.search.search_trakt(read=lambda *_: (), cancelled=lambda: False)
        self.assertEqual(self.press('back'), action)
        self.assertEqual(self.press('up'), original)
        self.assertIs(self.tabs.active, self.search)
