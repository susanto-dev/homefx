"""Check the dashboard comparison against known membership and time ties."""
import unittest
from unittest.mock import patch

from tools import benchmark_show_comparison as benchmark


class ShowComparisonWorkloadTests(unittest.TestCase):
    def test_each_group_preserves_title_order_or_chronological_ties(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        groups = []

        def capture(client, query='', **kwargs):
            result = invoke(client, query, **kwargs)
            if query == '?action=compare_shows':
                for event in result[1].events:
                    if event[0] == 'search_select' and event[2][0].startswith('Synthetic show'):
                        groups.append([int(label.split()[2]) for label in event[2]])
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', capture):
            report = benchmark.measure()
        expected = {
            'dashboard_all': list(range(1, 11)),
            'dashboard_started': [1, 2, 3, 4, 5],
            'dashboard_new': [6],
            'dashboard_current': [7, 8],
            'dashboard_upcoming': [10, 7, 4, 1, 2],
            'dashboard_paused': [3, 5, 1],
            'dashboard_unknown_watch': [5, 9],
            'dashboard_no_aired': [10],
        }
        self.assertEqual(groups, [group for ids in expected.values() for group in (ids, ids)])
        self.assertEqual(report, dict(widget_gets=288, comparison_gets=36, navigation_gets=0,
                                      counts={feed: len(ids) for feed, ids in expected.items()}))
