"""A smaller Kodi directory can still read both service pages."""
import tracemalloc
from unittest import TestCase
from unittest.mock import patch

from tools import benchmark_widget_startup as startup


class WidgetStartupTests(TestCase):
    def test_reopened_routes_check_access_and_fetch_the_complete_list(self):
        with patch.object(startup, 'perf_counter_ns', side_effect=[10, 35, 100, 120] * 4):
            result = startup.measure()
        self.assertFalse(result['live_network'] or result['tv_measurement'])
        for route, count in (('widget', 101), ('browse_page', 20)):
            for phase, elapsed in (('first_open', 25), ('reopen', 20)):
                sample = result[route][phase]
                self.assertEqual(sample['directory_ns'], elapsed)
                self.assertEqual(sample['titles'], count)
                self.assertEqual((sample['gets'], sample['item_pages']), (5, 2))
                self.assertGreater(sample['peak_bytes'], 0)
        self.assertFalse(tracemalloc.is_tracing())
        self.assertNotRegex(str(result), r'synthetic|plugin://|/users/|trakt-list|ref=')

    def test_missing_title_during_traced_pass_invalidates_the_measurement(self):
        screen = startup.load.dev.VideoScreen
        submit = screen.addDirectoryItems

        def incomplete(self, handle, items, totalItems):
            ok = submit(self, handle, items, totalItems)
            if tracemalloc.is_tracing():
                self.rows.pop(0)
            return ok

        with patch.object(screen, 'addDirectoryItems', incomplete):
            with self.assertRaises(AssertionError):
                startup._sample(paged=True, memory=True)
        self.assertFalse(tracemalloc.is_tracing())

    def test_an_interrupted_reopen_restores_the_profiler(self):
        workload = startup.load._Workload
        invoke = workload.open

        def interrupt(self, service, target):
            if tracemalloc.is_tracing() and service.elapsed == self.setup_service.elapsed + 2:
                raise RuntimeError('interrupted')
            return invoke(self, service, target)

        with patch.object(workload, 'open', interrupt):
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                startup._sample(paged=False, memory=True)
        self.assertFalse(tracemalloc.is_tracing())

    def test_external_trace_is_left_untouched(self):
        with patch.object(tracemalloc, 'is_tracing', return_value=True), patch.object(tracemalloc, 'stop') as stop:
            with self.assertRaisesRegex(RuntimeError, 'Existing memory trace'):
                startup.measure()
        stop.assert_not_called()
