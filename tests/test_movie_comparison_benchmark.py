"""Check last-page membership independently of the displayed counts."""
import unittest
from unittest.mock import patch

from tools import benchmark_movie_comparison as benchmark


class MovieComparisonWorkloadTests(unittest.TestCase):
    def test_overlapping_lists_and_watched_override_across_all_eight_groups(self):
        client = benchmark.catalogue.dev.DevelopmentVideoTests
        invoke = client.invoke
        details, pages = [], []

        def capture(case, query='', **kwargs):
            result = invoke(case, query, **kwargs)
            if query == '?action=compare_movies':
                details.extend(body for _, body in result[1].details)
                pages.extend(event[2] for event in result[1].events
                             if event[0] == 'search_select' and event[1].startswith('Matching movies'))
            return result

        with patch.object(client, 'invoke', capture):
            report = benchmark.measure()
        self.assertEqual(report, dict(gets=105, navigation_gets=0, undated_matches=180, counts={
            'all': 9000, 'unwatched': 8900, 'released_unwatched': 4450, 'unfinished': 98,
            'upcoming': 2700, 'watched': 100, 'released_no_pause': 4352, 'undated_unwatched': 1780,
        }))
        miss = pages.pop(0)
        self.assertIn('No matching movies', miss[0])
        self.assertEqual(miss[1], 'Change search…')
        # IDs below 10100 are watched. Only endings 8 and 9 lack dates.
        matches = [f'Synthetic movie {i}' for i in range(10100, 11000) if i % 10 >= 8]
        self.assertEqual([title for page in pages[:-1] for title in page[:20]], matches)
        self.assertEqual(pages[-1], pages[-2])
        match_detail = details.pop()
        self.assertIn(matches[-1], match_detail)
        self.assertIn('Watch status: unwatched', match_detail)
        self.assertIn('Date unknown', match_detail)

        last_titles = (10099, 18999, 18994, 11070, 10097, 10099, 18994, 18999)
        for index, (body, ident) in enumerate(zip(details, last_titles, strict=True)):
            self.assertIn(f'Synthetic movie {ident}', body)
            status = 'watched' if index in (0, 4, 5) else 'unwatched'
            self.assertIn('Watch status: ' + status, body)
            self.assertEqual('Unfinished progress: 25%.' in body, index == 3)
        self.assertIn('Upcoming 2026-01-02 UTC', details[4])
        self.assertIn('Date unknown', details[-1])
