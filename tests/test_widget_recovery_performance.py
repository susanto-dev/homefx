"""A late list limit must not look like a successfully opened empty widget."""
from unittest import TestCase
from unittest.mock import patch

from tools import benchmark_widget_recovery as recovery


class WidgetRecoveryPerformanceTests(TestCase):
    def test_wait_is_shared_and_does_not_extend_across_directory_reopens(self):
        # A simulated wait must never appear in the measured directory cost.
        with patch.object(recovery, 'perf_counter_ns', side_effect=[50, 74] * 7):
            result = recovery.measure()
        self.assertFalse(result['live_network'] or result['tv_measurement'])
        for name, offset, gets, titles in (
                ('first_open', 0, 5, 101), ('limited', 1, 5, None),
                ('blocked_page', 2, 0, None), ('blocked_widget', 17, 0, None),
                ('recovered', 18, 5, 101), ('reopened', 19, 5, 101),
                ('empty_control', 20, 4, 0)):
            with self.subTest(name=name):
                self.assertEqual(result[name], dict(virtual_seconds=offset, directory_ns=24,
                                                    success=titles is not None, gets=gets,
                                                    titles=titles, tiles=titles or 0))
        for name, offset, remaining in (('wait_started', 1, 17), ('wait_last_second', 17, 1), ('wait_over', 18, 0)):
            self.assertEqual(result[name], dict(virtual_seconds=offset, remaining_seconds=remaining, gets=0))
        self.assertNotRegex(str(result), r'synthetic|plugin://|/users/|trakt-list|ref=')

    def test_partial_page_after_failure_invalidates_the_measurement(self):
        invoke = recovery.load._Workload.open

        def partial(work, service, target):
            ok, screen = invoke(work, service, target)
            if service.throttle:
                screen.rows.append(('unexpected', None, False))
            return ok, screen

        with patch.object(recovery.load._Workload, 'open', partial):
            with self.assertRaises(AssertionError):
                recovery.measure()
