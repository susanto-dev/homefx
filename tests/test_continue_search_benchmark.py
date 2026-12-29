"""Check pause ordering and media scope at the account candidate boundary."""
import unittest
from unittest.mock import patch

from tools import benchmark_continue_search as benchmark


class ContinueSearchWorkloadTests(unittest.TestCase):
    def test_each_scope_preserves_newest_first_order_with_shared_numeric_ids(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        sessions = []

        def capture(client, query='', **kwargs):
            result = invoke(client, query, **kwargs)
            if query == '?action=find_continue':
                sessions.append([e[2] for e in result[1].events if e[0] == 'search_select'])
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', capture):
            report = benchmark.measure()
        self.assertEqual(report, {
            'mixed': dict(gets=58, matches=50, navigation_gets=0),
            'movies': dict(gets=28, matches=25, navigation_gets=0),
            'episodes': dict(gets=32, matches=25, navigation_gets=0),
            'over_limit': dict(gets=2, matches=0)})
        (_, _, mixed, _, _), (_, _, movies, _, _), (_, _, episodes, _, _), (scope,) = sessions
        self.assertEqual(scope[1], 'Movies only')
        for labels, order in ((mixed, range(50, 0, -1)), (movies, range(49, 0, -2)), (episodes, range(50, 0, -2))):
            self.assertEqual(labels[-1], 'Change search')
            for label, index in zip(labels[:-1], order, strict=True):
                self.assertIn(f'Synthetic pause {index:02}', label)
                self.assertTrue(label.startswith('Movie' if index % 2 else 'Episode'))
