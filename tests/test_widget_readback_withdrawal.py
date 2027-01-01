"""A local widget poll can withdraw a saved list or switch profiles during readback."""
from unittest import TestCase

import test_widget_history as history
import test_widget_lists as lists
from resources.lib.trakt_auth import TokenSet
from tools.widget_history import check_pending_history
from tools.widget_lists import check_saved_list, check_watchlist
from tools.widget_source import WidgetSource


class ReadbackWithdrawalTests(TestCase):
    def fixture(self, kind):
        case = kind()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def saved_removal(self, after):
        case = self.fixture(lists.WidgetListTests)
        case.lose_removal()
        case.items.clear()

        def poll():
            if case.calls and after in case.calls[-1]:
                case.preferences.save('synthetic-a', [])
            return case.generation

        source = WidgetSource(case.generation, lambda: False, poll, account='synthetic-a')
        result = check_saved_list(case.folder, source, case.ref,
                                  session=case.reopen()._session, preferences=case.preferences)
        reads = sum('/items?' in path for path in case.calls)
        self.assertEqual(case.check_folder(), 'pending')
        case.reopen().select_lists(['trakt-list:1'])
        self.assertEqual(case.check_folder(), 'observed')
        case.record.assert_called_once()
        return result, reads

    def test_unpin_during_ownership_check_skips_list_items(self):
        self.assertEqual(self.saved_removal('/users/likes/lists?'), ('pending', 0))

    def test_unpin_after_last_page_preserves_pending_removal(self):
        self.assertEqual(self.saved_removal('/items?'), ('stale', 1))

    @staticmethod
    def switch_after_settings(case):
        def poll():
            if case.calls and case.store.snapshot().generation == case.generation:
                case.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
            return case.generation

        return WidgetSource(case.generation, lambda: False, poll, account='synthetic-a')

    def test_watchlist_check_stops_before_reading_for_replaced_session(self):
        case = self.fixture(lists.WidgetListTests)
        case.lose_watchlist_removal()
        result = check_watchlist(case.folder, self.switch_after_settings(case),
                                 session=case.reopen()._session, read_membership=case.read)
        case.read.assert_not_called()
        self.assertEqual(case.calls, ['/users/settings'])
        self.assertEqual(result, 'pending')
        case.record.assert_called_once()

    def test_history_check_stops_before_reading_for_replaced_session(self):
        case = self.fixture(history.WidgetHistoryTests)
        case.lose_movie_undo()
        result = check_pending_history(case.journal, self.switch_after_settings(case),
                                       session=case.session, sole_reporter=case.sole, read=case.read)
        case.read.assert_not_called()
        self.assertEqual(case.calls, ['/users/settings'])
        self.assertEqual(result, 'pending')
        case.record.assert_called_once()
