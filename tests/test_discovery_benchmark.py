"""Endpoint and result budgets for explicit metadata-only discovery."""
import unittest
from unittest.mock import patch

from tools import benchmark_discovery as discovery


class DiscoveryWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = discovery.measure()

    def test_report_contains_only_fixed_actions_and_aggregate_counts(self):
        self.assertEqual(set(self.report), {'movie_search', 'show_search', 'related_movies'})
        for phases in self.report.values():
            self.assertEqual(set(phases), {'first', 'last', 'last_reopen', 'detail', 'offline', 'retry',
                                           'result_removed', 'detail_reopen', 'source_removed'})
            for sample in phases.values():
                self.assertEqual(set(sample), {'gets', 'discovery_reads', 'titles'})
                self.assertTrue(all(type(count) is int and count >= 0 for count in sample.values()))

    def test_final_provider_page_is_required_even_for_first_display_page(self):
        for name, phases in self.report.items():
            with self.subTest(action=name):
                self.assertEqual(phases['first'], dict(gets=7, discovery_reads=2, titles=20))
                self.assertEqual(phases['offline'], dict(gets=7, discovery_reads=2, titles=0))
                self.assertEqual(phases['retry'], phases['first'])

    def test_deep_page_and_details_revalidate_result_and_source(self):
        for name, phases in self.report.items():
            with self.subTest(action=name):
                for key in ('last', 'last_reopen', 'detail', 'detail_reopen'):
                    self.assertEqual(phases[key], dict(gets=7, discovery_reads=2, titles=1))
                self.assertEqual(phases['result_removed'], dict(gets=7, discovery_reads=2, titles=0))
                self.assertEqual(phases['source_removed'], dict(gets=5, discovery_reads=0, titles=0))

    def test_same_count_with_a_history_request_cannot_pass(self):
        original = discovery.dev.PagedFramedService.respond

        def substitute(service, host, method, path, body, headers):
            response = original(service, host, method, path, body, headers)
            if path.startswith('/search/movie?'):
                service.requests[-1] = (host, method, '/users/me/watched/movies', body)
            return response

        with patch.object(discovery.dev.PagedFramedService, 'respond', substitute):
            with self.assertRaisesRegex(AssertionError, 'Unexpected discovery request sequence'):
                discovery.measure()
