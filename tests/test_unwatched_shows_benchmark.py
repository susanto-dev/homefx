"""Check story order, pause identity and group navigation independently."""
import unittest
from unittest.mock import patch

from tools import benchmark_unwatched_shows as benchmark


class UnwatchedShowWorkloadTests(unittest.TestCase):
    def test_search_and_season_jumps_share_one_unwatched_snapshot(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        details, pages, matches = [], [], []

        def capture(client, query='', **kwargs):
            result = invoke(client, query, **kwargs)
            if query == '?action=unwatched_by_show':
                details.extend(body for _, body in result[1].details)
                pages.extend(e[2] for e in result[1].events
                             if e[0] == 'search_select' and e[1].startswith('Synthetic series 10 — page'))
                matches.extend(e[2] for e in result[1].events
                               if e[0] == 'search_select' and e[1].startswith('Matching episodes — page'))
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', capture):
            report = benchmark.measure()
        self.assertEqual(report, dict(widget_gets=138, browser_gets=46, navigation_gets=0,
                                      all_episodes=960, next_episodes=10, paused_episodes=10,
                                      all_matches=100, show_matches=10))
        self.assert_search_order(matches)
        self.assert_season_navigation(pages, details)

    def assert_search_order(self, matches):
        # 'episode 1' also matches watched episode 1 and upcoming episode 100.
        # Only 10–19 qualify, newest first across shows and in story order within one.
        self.assertEqual([label for page in matches[:-1] for label in page[:20]],
                         [f'Synthetic series {i:02} — S1E{n} — Synthetic episode {n}'
                          for n in range(19, 9, -1) for i in range(1, 11)])
        self.assertEqual(matches[-1], tuple(f'Synthetic series 10 — S1E{n} — Synthetic episode {n}'
                                            for n in range(10, 20)) + ('Change search…',))

    def assert_season_navigation(self, pages, details):
        first, landing, resumed, last, back, restored = pages
        self.assertEqual(first[:20], tuple(f'Synthetic series 10 — S1E{n} — Synthetic episode {n}'
                                           for n in range(2, 22)))
        self.assertEqual(landing[:20], tuple(f'Synthetic series 10 — S1E{n} — Synthetic episode {n}'
                                             for n in range(42, 51)) +
                         tuple(f'Synthetic series 10 — S2E{n} — Synthetic episode {n + 50}' for n in range(1, 12)))
        self.assertEqual(resumed, landing)
        self.assertEqual(last[:16], tuple(f'Synthetic series 10 — S2E{n} — Synthetic episode {n + 50}'
                                          for n in range(32, 48)))
        self.assertEqual(back, last)
        self.assertEqual(restored, last)
        following, paused, season_start, final = details
        self.assertIn(first[0], following)
        self.assertNotIn('Last paused', following)
        self.assertIn('Synthetic series 10 — S2E3 — Synthetic episode 53', paused)
        self.assertIn('Unfinished progress: 25%.', paused)
        self.assertIn('Last paused: 2026-11-10 12:00 UTC', paused)
        self.assertIn('Synthetic series 10 — S2E1 — Synthetic episode 51', season_start)
        self.assertIn('Aired 2025-02-21 00:00 UTC', season_start)
        self.assertIn('Watch status: unwatched', season_start)
        self.assertIn(last[15], final)
        self.assertIn('Watch status: unwatched', final)
