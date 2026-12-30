"""Check the shared cooldown, renewed membership and aggregate-only report."""
from unittest import TestCase
from unittest.mock import patch

from tools import benchmark_midnight_recovery as recovery


class MidnightRecoveryTests(TestCase):
    def test_recovery_cost_excludes_the_virtual_wait(self):
        with patch.object(recovery, 'perf_counter_ns', side_effect=[100, 123] * 11):
            report = recovery.measure()
        self.assertEqual(len(report), 11)
        self.assertEqual(sum(row['gets'] for row in report.values()), 33)
        self.assertEqual(sum(row['tiles'] for row in report.values()), 8)
        self.assertEqual(sum(row['details'] for row in report.values()), 2)
        self.assertTrue(all(row['invocation_ns'] == 23 for row in report.values()))
        self.assertNotRegex(str(report), r'(?i)synthetic|plugin://|/users/|ref=|trakt:')
        for key in ('blocked_calendar', 'blocked_detail'):
            self.assertEqual(report[key]['gets'], 0)
            self.assertFalse(report[key]['success'])
        deadline = report['limited']['virtual_seconds'] + 600
        self.assertEqual(report['blocked_detail']['virtual_seconds'], deadline - 1)
        self.assertEqual(report['calendar_reopened']['virtual_seconds'], deadline)
        self.assertTrue(report['calendar_reopened']['success'])

    def test_equal_tile_counts_cannot_mask_a_stale_directory(self):
        screen = recovery.load.dev.VideoScreen
        submit = screen.addDirectoryItems
        prior = []

        def stale(self, handle, items, totalItems):
            if items and 'route=trakt_calendar_details' in items[0][0]:
                if prior:
                    items = prior
                else:
                    prior.extend(items)
            return submit(self, handle, items, totalItems)

        with patch.object(screen, 'addDirectoryItems', stale), self.assertRaises(AssertionError):
            recovery.measure()
        self.assertEqual(len(prior), 2)
