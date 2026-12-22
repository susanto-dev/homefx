"""Check aggregate results and failure detection in the offline catalogue workload."""
import unittest
from unittest.mock import patch

from tools import benchmark_catalogue as benchmark


class CatalogueWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = benchmark.measure()

    def test_mixed_feeds_and_direct_pages_still_read_both_lists_in_full(self):
        for name, count in [('first', 161), ('shared', 41), ('first_page', 20), ('last_page', 1)]:
            with self.subTest(view=name):
                self.assertEqual(self.report[name], {'gets': 7, 'item_reads': 4, 'rows': count})
        self.assertEqual(self.report['reopen'], self.report['first'])

    def test_local_search_reads_lists_once_across_five_dialog_pages(self):
        self.assertEqual(self.report['search_first'], {'gets': 7, 'item_reads': 4, 'rows': 81})
        self.assertEqual(self.report['search_reopen'], self.report['search_first'])

    def test_failure_on_final_response_discards_every_result_until_explicit_retry(self):
        for prefix in ('', 'search_'):
            with self.subTest(prefix=prefix):
                self.assertEqual(self.report[prefix + 'offline'], {'gets': 7, 'item_reads': 4, 'rows': 0})
                self.assertEqual(self.report[prefix + 'retry'], self.report[prefix + 'first'])

    def test_report_exposes_only_named_aggregate_counters(self):
        self.assertEqual(set(self.report), {'first', 'reopen', 'shared', 'first_page', 'last_page',
                                            'search_first', 'search_reopen', 'offline', 'search_offline',
                                            'retry', 'search_retry'})
        for sample in self.report.values():
            self.assertEqual(set(sample), {'gets', 'item_reads', 'rows'})
            self.assertTrue(all(type(value) is int and value >= 0 for value in sample.values()))

    def test_unexpected_query_or_history_path_cannot_pass_with_same_request_count(self):
        workload = benchmark.CatalogueWorkload()
        for path in ('/users/me/watched/movies', '/search/movie?query=synthetic',
                     '/users/me/lists?page=1&limit=100&query=synthetic'):
            with self.subTest(path=path):
                workload.calls = [*benchmark.ACCOUNT, *benchmark.ITEM_PAGES]
                workload.calls[-1] = path
                with self.assertRaises(AssertionError):
                    workload.counts(161)

    def test_rejected_widget_submission_cannot_pass_as_a_complete_read(self):
        with patch.object(benchmark.CatalogueWorkload, 'addDirectoryItems', return_value=False):
            with self.assertRaises(AssertionError):
                benchmark.measure()
