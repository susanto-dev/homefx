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
                sessions.append([event[1:3] for event in result[1].events if event[0] == 'search_select'])
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', capture):
            report = benchmark.measure()
        self.assertEqual(report, {
            'at_limit': {'gets': 2, 'days_shown': 7, 'episodes': 1000,
                         'day_pages': 50, 'week_matches': 112, 'navigation_gets': 0},
            'over_limit': {'gets': 2, 'days_shown': 0}})
        picks, ((_, scope),) = sessions
        self.assertEqual(scope[0], 'Personal calendar')
        self.assertEqual(picks[1][1], tuple(f'2026-12-{day} UTC (0)' for day in range(25, 31))
                         + ('2026-12-31 UTC (1000)', 'Find in this week…'))
        first = datetime(2026, 12, 31, 7, 20)
        episodes = []
        for i in range(1000):
            time = (first + timedelta(minutes=i)).strftime('%H:%M')
            episodes.append(f'{time} UTC — Synthetic series {i % 100 + 1} — '
                            f'S1E{i // 100 + 1} — Synthetic episode {i + 1}')
        matches = ['2026-12-31 ' + title for i, title in enumerate(episodes, 1) if str(i).startswith('1')]
        for heading, titles in [('2026-12-31 UTC', episodes), ('Matching episodes', matches)]:
            for start in range(0, len(titles), 20):
                page = f'{heading} — page {start // 20 + 1}'
                labels = [labels for name, labels in picks if name == page]
                expected = titles[start:start + 20]
                if start:
                    expected.append('Previous page')
                if start + 20 < len(titles):
                    expected.append('Next page')
                expected.append('Go to page…')
                if heading == 'Matching episodes':
                    expected.append('Change search…')
                self.assertTrue(labels, page)
                for shown in labels:
                    self.assertEqual(shown, tuple(expected), page)
