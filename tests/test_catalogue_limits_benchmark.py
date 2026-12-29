"""Exercise Development Video at the catalogue and saved-list limits."""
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
            before = client.service.elapsed
            result = invoke(client, query, **kwargs)
            if query == '?action=time_catalogue':
                cls.reads.append(client.service.requests[start:])
                cls.times.append((before, client.service.elapsed))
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
            before = client.service.elapsed
            result = invoke(client, query, **kwargs)
            if query == '?action=time_list':
                reads.extend(client.service.requests[start:])
                # Simulated time includes the user's pause, while the displayed load must exclude it.
                self.assertEqual(client.service.elapsed - before, 15 + 23 * 0.25)
                [(_, report)] = result[1].details
                self.assertIn('List load: 5.75 seconds.', report)
                self.assertIn('Initial lookup: 0.75 seconds. Content load: 5.00 seconds.', report)
            return result

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', trace):
            self.assertEqual(benchmark.measure_selected_list(), dict(gets=23, item_reads=20, titles=2000,
                                                                     movies=1000, shows=1000, skipped=0))
        paths = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
        paths.extend(f'/users/synthetic-owner/lists/5/items?extended=full&page={page}&limit=100'
                     for page in range(1, 21))
        self.assertEqual(reads, [('api.trakt.tv', 'GET', path, None) for path in paths])

    def _trace_search(self, action, measure):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        reads, pages = [], []

        def trace(client, query='', **kwargs):
            start = len(client.service.requests)
            ok, screen = invoke(client, query, **kwargs)
            if query == f'?action={action}':
                reads.extend(client.service.requests[start:])
                for event in screen.events:
                    if event[0] == 'search_select' and 'Previous page' in event[2]:
                        self.assertNotIn('Next page', event[2])
                        pages.append(event[2][:20])
            return ok, screen

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', trace):
            return measure(), reads, pages

    def test_finder_reaches_the_last_saved_list_without_fetching_titles(self):
        invoke = benchmark.dev.DevelopmentVideoTests.invoke
        reads, choices, folders = [], [], []

        def trace(client, query='', **kwargs):
            start = len(client.service.requests)
            ok, screen = invoke(client, query, **kwargs)
            if query == '?action=find_list':
                reads.extend(client.service.requests[start:])
                choices.extend(e[2] for e in screen.events if e[0] == 'search_select')
                folders.extend(screen.folders)
            return ok, screen

        with patch.object(benchmark.dev.DevelopmentVideoTests, 'invoke', trace):
            self.assertEqual(benchmark.measure_find_list(), dict(gets=3, matches=100, folders=1))
        self.assertEqual(reads, self.reads[0][:3])
        self.assertEqual(choices[0], ('Change search',))
        self.assertEqual(choices[1][-1], 'Change search')
        self.assertEqual(choices[1][:-1], tuple(f'List {i} — Synthetic collection {i:03}' for i in range(1, 101)))
        [folder] = folders
        self.assertNotRegex(folder.lower(), 'synthetic|collection|owner')

    def test_check_lists_flags_first_and_last_missing_and_preserves_all_saved_links(self):
        with benchmark._saved_lists(benchmark._ListIndex, 100) as client:
            def links():
                ok, picker = client.invoke('?route=trakt_browse_sources')
                self.assertTrue(ok)
                self.assertEqual(len(picker.rows), 100)
                return [url for url, _, _ in picker.rows]

            def check(expected):
                start = len(client.service.requests)
                ok, screen = client.invoke('?action=check_lists')
                self.assertTrue(ok)
                self.assertEqual(client.service.requests[start:], self.reads[0][:3])
                self.assertFalse(screen.rows or screen.folders)
                [(_, report)] = screen.details
                self.assertEqual(report, expected)
                self.assertNotRegex(repr((screen.events, screen.details)).lower(),
                                    'synthetic|collection|90001|90100|plugin://|/users/')

            before = links()
            respond = client.service.respond

            def replacements(host, method, path, body, headers):
                status, data = respond(host, method, path, body, headers)
                # Same names, different lists at both ends of the saved selection.
                if path == benchmark.ACCOUNT[1]:
                    data[0]['ids']['trakt'] = 90001
                elif path == benchmark.ACCOUNT[2]:
                    data[0]['list']['ids']['trakt'] = 90100
                return status, data

            with patch.object(client.service, 'respond', replacements):
                check('Saved lists: 100\nFound: 98\nPersonal: 98\nLiked: 0\nMissing saved positions: 1, 100\n'
                      'This does not prove deletion. Keep your choices and retry later.')
            positions = ', '.join(str(i) for i in range(1, 101))
            with patch.object(client.service, 'hook', lambda host, method, path:
                              (200, []) if path in benchmark.ACCOUNT[1:] else None):
                check(f'Saved lists: 100\nFound: 0\nPersonal: 0\nLiked: 0\nMissing saved positions: {positions}\n'
                      'This does not prove deletion. Keep your choices and retry later.')
            check('Saved lists: 100\nFound: 100\nPersonal: 99\nLiked: 1\n'
                  'All saved lists found. This does not test titles or widget loading.')
            self.assertEqual(links(), before)

    def test_list_search_reaches_page_100_with_only_the_chosen_list(self):
        result, reads, pages = self._trace_search('search_list', benchmark.measure_list_search)
        self.assertEqual(result, dict(gets=23, item_reads=20, navigation_gets=0, matches=2000, last_page=100))
        self.assertEqual(reads, self.reads[0][:3] + self.reads[0][-20:])
        [last] = pages
        actual = [int(label.split('Synthetic title ')[1].split(' ')[0]) for label in last]
        self.assertEqual(actual, list(range(9980, 10000)))

    def test_date_search_visits_each_last_page_without_history_or_more_requests(self):
        result, reads, pages = self._trace_search('search_catalogue', benchmark.measure_date_search)
        self.assertEqual(result, dict(gets=103, item_reads=100, navigation_gets=0, matches=10000,
                                      released=5500, upcoming=2000, date_unknown=2500))
        self.assertEqual(reads, self.reads[0])
        # Confirm actual title identities on the final pages. Synthetic names
        # sort as text. Upcoming movies follow all first-day show premieres.
        released = [i for i in range(10000) if i % 20 < 10 or i % 20 == 11]
        later_movies = [i for i in range(10000) if i % 20 in (10, 12, 14)]
        undated = [i for i in range(10000) if i % 20 >= 15]
        premieres = [i for i in range(10000) if i % 20 == 13]
        released_movies = [i for i in released if i % 2 == 0]
        released_shows = [i for i in released if i % 2 == 1]
        groups = (released, later_movies, undated, later_movies, premieres, released_movies, released_shows)
        for page, indices in zip(pages, groups, strict=True):
            actual = [int(label.split('Synthetic title ')[1].split(' ')[0]) for label in page]
            self.assertEqual(actual, sorted(indices, key=str)[-20:])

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
        self.assertEqual([end - start for start, end in self.times], [25.75, 25.75, 25.75, 0, 25.75])
        self.assertEqual(blocked[0], throttled[1])
        self.assertEqual(retry[0] - throttled[1], 60)
        unavailable = dict(distinct=None, movies=None, shows=None, shared=None, unique=None)
        self.assertEqual(self.report['throttled'], dict(gets=103, item_reads=100, **unavailable))
        self.assertEqual(self.report['blocked'], dict(gets=0, item_reads=0, **unavailable))
        self.assertEqual(self.report['retry'], self.report['overlap'])
