"""Verify chronology and the read boundary independently of aggregate counts."""
from datetime import datetime, timedelta
import unittest
from unittest.mock import patch

from tools import benchmark_calendar_days as benchmark


class CalendarDayWorkloadTests(unittest.TestCase):
    def test_utc_rollover_and_overflow_at_the_calendar_limit(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        sessions = []

        def capture(client, query='', **kwargs):
            result = invoke(client, query, **kwargs)
            if query == '?action=calendar_days':
                sessions.append([event[2] for event in result[1].events if event[0] == 'search_select'])
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', capture):
            report = benchmark.measure()
        self.assertEqual(report, {
            'at_limit': {'gets': 2, 'days_shown': 7, 'episodes': 1000, 'navigation_gets': 0},
            'over_limit': {'gets': 2, 'days_shown': 0}})
        (_, days, episodes, _, _), (scope,) = sessions
        self.assertEqual(scope[0], 'Personal calendar')
        self.assertEqual(days, tuple(f'2026-12-{day} UTC (0)' for day in range(25, 31))
                         + ('2026-12-31 UTC (1000)',))
        first = datetime(2026, 12, 31, 7, 20)
        for i, label in enumerate(episodes):
            time = (first + timedelta(minutes=i)).strftime('%H:%M')
            self.assertEqual(label, f'{time} UTC — Synthetic series {i % 100 + 1} — '
                                    f'S1E{i // 100 + 1} — Synthetic episode {i + 1}')
