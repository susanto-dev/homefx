"""Exercise the Development Video catalogue timer at five full synthetic lists."""
import unittest
from unittest.mock import patch

from tools import benchmark_catalogue_limits as benchmark


class CatalogueLimitWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reads = []
        cls.times = []
        invoke = benchmark.dev.DevelopmentVideoTests.invoke

        def trace(client, query='', **kwargs):
            start = len(client.service.requests)
            result = invoke(client, query, **kwargs)
            if query == '?action=time_catalogue':
                cls.reads.append(client.service.requests[start:])
                cls.times.append(client.service.elapsed)
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', trace):
            cls.report = benchmark.measure()

    def test_report_exposes_only_aggregate_counts_or_unavailable_values(self):
        self.assertEqual(set(self.report), {'distinct', 'overlap', 'throttled', 'blocked', 'retry'})
        for sample in self.report.values():
            self.assertEqual(set(sample), {'gets', 'item_reads', 'distinct', 'movies', 'shows', 'shared', 'unique'})
            self.assertTrue(all(count is None or type(count) is int and count >= 0 for count in sample.values()))

    def test_full_lists_count_distinct_titles_and_memberships_separately(self):
        self.assertEqual(self.report['distinct'], dict(gets=103, item_reads=100, distinct=10000,
                                                       movies=5000, shows=5000, shared=0, unique=10000))
        self.assertEqual(self.report['overlap'], dict(gets=103, item_reads=100, distinct=9000,
                                                      movies=4500, shows=4500, shared=1000, unique=8000))

    def test_one_selected_list_reads_only_its_twenty_pages(self):
        reads = []
        invoke = benchmark.dev.DevelopmentVideoTests.invoke

        def trace(client, query='', **kwargs):
            start = len(client.service.requests)
            result = invoke(client, query, **kwargs)
            if query == '?action=time_list':
                reads.extend(client.service.requests[start:])
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', trace):
            self.assertEqual(benchmark.measure_selected_list(), dict(gets=23, item_reads=20, titles=2000,
                                                                     movies=1000, shows=1000, skipped=0))
        paths = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
        paths.extend(f'/users/synthetic-owner/lists/5/items?extended=full&page={page}&limit=100'
                     for page in range(1, 21))
        self.assertEqual(reads, [('api.trakt.tv', 'GET', path, None) for path in paths])

    def test_only_list_and_account_gets_occur_and_cooldown_opens_no_requests(self):
        # Inspect the real timer calls separately from the reported totals. A
        # history read substituted for a list page would have the same budget.
        paths = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
        for number in range(1, 6):
            owner = 'me' if number < 5 else 'synthetic-owner'
            paths.extend(f'/users/{owner}/lists/{number}/items?extended=full&page={page}&limit=100'
                         for page in range(1, 21))
        full = [('api.trakt.tv', 'GET', path, None) for path in paths]
        self.assertEqual(len(self.reads), 5)
        for phase, reads in zip(('distinct', 'overlap', 'throttled', 'blocked', 'retry'), self.reads):
            with self.subTest(phase=phase):
                self.assertEqual(reads, [] if phase == 'blocked' else full)

    def test_last_page_throttle_hides_partial_counts_until_explicit_retry(self):
        _, _, throttled, blocked, retry = self.times
        self.assertEqual(blocked, throttled)
        self.assertEqual(retry - throttled, 60)
        unavailable = dict(distinct=None, movies=None, shows=None, shared=None, unique=None)
        self.assertEqual(self.report['throttled'], dict(gets=103, item_reads=100, **unavailable))
        self.assertEqual(self.report['blocked'], dict(gets=0, item_reads=0, **unavailable))
        self.assertEqual(self.report['retry'], self.report['overlap'])
