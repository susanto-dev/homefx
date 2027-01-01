"""The final saved-library check can stop a Video source pass before another dialog."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_discovery as discovery
from tools.source_discovery import DiscoveryTiming


class SourceInterruptionTests(TestCase):
    def setUp(self):
        self.case = case = discovery.WidgetDiscoveryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.menu = case.source_menu
        self.guard = case.movie._library_guard
        case.movie._library_guard = self.check = Mock(wraps=self.guard)
        case.picker.return_value = -1

    def interrupt(self, tick, change):
        case = self.case
        self.check.reset_mock()
        case.picker.reset_mock()
        case.reads.clear()

        def check():
            self.guard()
            if self.check.call_count == tick:
                change()

        self.check.side_effect = check

    def test_shutdown_before_progress_never_opens_the_dialog_or_starts_a_reader(self):
        case = self.case
        ticks = []
        self.assertEqual(case.discover(before_group=lambda _: ticks.append(self.check.call_count) or False),
                         'cancelled')
        self.interrupt(ticks[0], lambda: setattr(case, 'abort', True))
        progress = Mock(return_value=True)
        self.assertEqual(case.discover(before_group=progress), 'cancelled')
        progress.assert_not_called()
        case.picker.assert_not_called()
        self.assertEqual((case.reads, self.menu.waits_ns, self.menu.timing), ([], {}, DiscoveryTiming(total_ns=0)))
        case.assert_no_recording()

    def test_abort_before_early_choice_cannot_be_cleared_by_a_later_dialog(self):
        case = self.case
        ticks = []
        self.assertEqual(case.discover(when_ready=lambda _: ticks.append(self.check.call_count) or -1), 'cancelled')
        self.interrupt(ticks[0], lambda: setattr(case, 'abort', True))

        def keep_checking(_):
            case.abort = False
            return 1

        ready = Mock(side_effect=keep_checking)
        self.assertEqual(case.discover(when_ready=ready), 'cancelled')
        ready.assert_not_called()
        case.picker.assert_not_called()
        self.assertEqual(case.reads, [('local', case.movie.identity)])
        self.assertEqual(self.menu.waits_ns, {'local': 3})
        self.assertEqual(self.menu.timing, DiscoveryTiming(first_match_ns=3, total_ns=3))
        case.assert_no_recording()

    def test_revoked_local_grant_before_manual_search_blocks_its_progress_and_read(self):
        case = self.case
        ticks = {}
        rows = []
        search = Mock(return_value=[])

        def progress(group):
            ticks[group] = self.check.call_count
            return group != 'external'

        def local(title):
            rows[:] = case.reader('local', 3, discovery.FILE)(title)
            return rows

        def choose(update):
            return case.discover(local=local, before_group=update, search=search,
                                 reviewed=True, configured=True, enabled=True)

        case.picker.return_value = 'search'
        self.assertEqual(choose(progress), 'cancelled')
        self.interrupt(ticks['external'], rows.clear)
        prompts = Mock(return_value=True)
        self.assertEqual(choose(prompts), 'cancelled')
        self.assertEqual([call.args[0] for call in prompts.call_args_list], ['local', 'supplied', 'cloud'])
        search.assert_not_called()
        case.picker.assert_called_once()
        self.assertEqual(self.menu.timing, DiscoveryTiming(3, 100, 100, 100))
        case.assert_no_recording()
