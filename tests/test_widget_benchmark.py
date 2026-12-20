"""Check synthetic workload coverage without timing thresholds."""
import unittest
from unittest.mock import patch

from tools import benchmark_widgets


class WidgetBenchmarkTests(unittest.TestCase):
    def test_fresh_invocations_count_reads_and_exclude_navigation_tiles(self):
        result = benchmark_widgets.measure()
        self.assertFalse(result.pop('live_network'))
        self.assertFalse(result.pop('tv_measurement'))
        expected = {'first_row': (101, 5, 2), 'repeat_row': (101, 5, 2),
                    'two_rows_serial': (202, 10, 4), 'first_page': (20, 5, 2), 'last_page': (1, 5, 2)}
        self.assertEqual(result.keys(), expected.keys())
        for key, (titles, requests, pages) in expected.items():
            with self.subTest(workload=key):
                counts = result[key]
                self.assertGreaterEqual(counts.pop('seconds'), 0)
                self.assertEqual(counts, {'titles': titles, 'title_links': titles,
                                          'requests': requests, 'item_requests': pages})

    def test_rejected_submission_cannot_be_reported_as_a_fast_load(self):
        with patch.object(benchmark_widgets._Directory, 'addDirectoryItems', return_value=False):
            with self.assertRaisesRegex(RuntimeError, 'Synthetic directory load failed'):
                benchmark_widgets.measure()
