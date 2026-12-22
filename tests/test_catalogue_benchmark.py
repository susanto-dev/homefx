"""Check aggregate results and failure detection in the offline catalogue workload."""
import unittest
from unittest.mock import patch

from tools import benchmark_catalogue as benchmark


DATE_ROWS = {'catalogue_released_movies': 40, 'catalogue_released_shows': 39,
             'catalogue_upcoming_movies': 39, 'catalogue_upcoming_shows': 40}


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

    def test_typed_date_rows_reopen_and_recover_after_the_last_page_fails(self):
        for feed, count in DATE_ROWS.items():
            with self.subTest(feed=feed):
                self.assertEqual(self.report[feed], {'gets': 7, 'item_reads': 4, 'rows': count})
                self.assertEqual(self.report[feed + '_reopen'], self.report[feed])
                self.assertEqual(self.report[feed + '_offline'], {'gets': 7, 'item_reads': 4, 'rows': 0})
                self.assertEqual(self.report[feed + '_retry'], self.report[feed])
                delta = 1 if 'released' in feed else -1
                self.assertEqual(self.report[feed + '_rollover'],
                                 {'gets': 7, 'item_reads': 4, 'rows': count + delta})

    def test_upcoming_details_revalidate_the_date_before_display(self):
        for feed in ('catalogue_upcoming_movies', 'catalogue_upcoming_shows'):
            with self.subTest(feed=feed):
                self.assertEqual(self.report[feed + '_detail'], {'gets': 7, 'item_reads': 4, 'rows': 1})
                self.assertEqual(self.report[feed + '_stale'], {'gets': 7, 'item_reads': 4, 'rows': 0})

    def test_report_exposes_only_named_aggregate_counters(self):
        dates = {feed + phase for feed in DATE_ROWS for phase in ('', '_reopen', '_offline', '_retry', '_rollover')}
        dates.update(feed + phase for feed in ('catalogue_upcoming_movies', 'catalogue_upcoming_shows')
                     for phase in ('_detail', '_stale'))
        self.assertEqual(set(self.report), {*dates, 'first', 'reopen', 'shared', 'first_page', 'last_page',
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
