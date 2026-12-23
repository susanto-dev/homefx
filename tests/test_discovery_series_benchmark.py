"""Read and display budgets for browsing a discovered show's seasons and episodes."""
import unittest
from unittest.mock import patch

from tools import benchmark_discovery_series as benchmark


class DiscoverySeriesWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = benchmark.measure()

    def test_report_contains_only_fixed_phases_and_aggregate_counts(self):
        self.assertEqual(set(self.report), {'first', 'offline', 'retry', 'episodes', 'detail', 'stale'})
        for sample in self.report.values():
            self.assertEqual(set(sample), {'gets', 'season_reads', 'history_reads', 'rows', 'details'})
            self.assertTrue(all(type(value) is int and value >= 0 for value in sample.values()))

    def test_final_season_failure_hides_all_rows_and_defers_history_until_retry(self):
        self.assertEqual(self.report['first'], dict(gets=58, season_reads=50, history_reads=2, rows=50, details=0))
        self.assertEqual(self.report['offline'], dict(gets=56, season_reads=50, history_reads=0, rows=0, details=0))
        self.assertEqual(self.report['retry'], self.report['first'])

    def test_episode_list_and_detail_only_reload_the_selected_season(self):
        self.assertEqual(self.report['episodes'], dict(gets=9, season_reads=1, history_reads=2, rows=100, details=0))
        self.assertEqual(self.report['detail'], dict(gets=9, season_reads=1, history_reads=2, rows=0, details=1))
        self.assertEqual(self.report['stale'], dict(gets=5, season_reads=0, history_reads=0, rows=0, details=0))

    def test_wrong_final_episode_identity_cannot_pass_on_counts_alone(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        changed = []

        def swap_identity(client, *args, **kwargs):
            ok, screen = invoke(client, *args, **kwargs)
            if len(screen.rows) == 100:
                last = screen.rows[-1][1].tag.values
                if last.get('type') == 'episode':
                    ids = last['ids'][0]
                    changed.append(ids['trakt'])
                    ids['trakt'] = '14999'
            return ok, screen

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', swap_identity):
            with self.assertRaises(AssertionError):
                benchmark.measure()
        self.assertEqual(changed, ['15000'])
