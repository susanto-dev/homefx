"""Paged directory navigation against synthetic account/list responses only."""
import math
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import trakt_widget_routes as routes
from resources.lib import routes as preview_routes
from resources.lib.trakt_client import ApiError, Response


class PagedTitleUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': 1000 + i},
                       'title': 'Synthetic title ' + str(i)}} for i in range(101)]
        self.items[20] = {'type': 'show', 'show': {'ids': {'trakt': 1020}, 'title': 'Synthetic show'}}
        self.results = [{'ids': {'trakt': 3000 + i}, 'title': 'Result ' + str(i)} for i in range(41)]
        self.intercept = self.response
        self.library = self.reopen()

    @staticmethod
    def paged(path, entries):
        query = parse_qs(urlsplit(path).query)
        page, limit = int(query['page'][0]), int(query['limit'][0])
        return Response(200, headers={'x-pagination-page': str(page),
            'x-pagination-page-count': str(math.ceil(len(entries) / limit))},
            body=entries[(page - 1) * limit:page * limit])

    def response(self, path):
        if '/lists/1/items?' in path:
            return self.paged(path, self.items)
        if path.startswith('/search/'):
            kind = urlsplit(path).path.split('/')[2]
            return self.paged(path, [{'type': kind, kind: row} for row in self.results])
        if '/related?' in path:
            return self.paged(path, self.results)
        return None

    def source_page(self, page=1):
        ref = self.library.widget_sources()['items'][0]['ref']
        return routes.url('trakt_list_page', ref=ref, page=page)

    def test_browse_sources_page_navigation_and_legacy_widget_are_separate(self):
        self.assertEqual(self.render(routes.url('trakt_browse_sources')).state, 'ready')
        first = self.rows[0][0]
        self.assertEqual(routes.parse(urlsplit(first).query)[0], 'trakt_list_page')
        self.assertFalse(any('/items?' in path for path in self.calls))
        self.assertEqual(self.render(first).state, 'ready')
        self.assertEqual(len(self.rows), 21)
        self.assertEqual([item.label for _, item, _ in self.rows[:20]],
                         ['Synthetic title ' + str(i) for i in range(20)])
        self.assertIn('Page 1 of 6 — 101 supported titles.', self.categories[-1])
        next_page, navigation, folder = self.rows[-1]
        self.assertEqual(navigation.label, 'Next page')
        self.assertTrue(folder)
        self.assertEqual(navigation.tag.values, {})
        self.assertEqual(self.render(next_page).state, 'ready')
        self.assertEqual(len(self.rows), 22)
        self.assertEqual(self.rows[0][1].label, 'Previous page')
        self.assertEqual(self.rows[0][0], first)
        self.assertEqual(self.rows[1][1].label, 'Synthetic show')
        self.assertTrue(self.rows[1][2])
        self.assertEqual(routes.parse(urlsplit(self.rows[1][0]).query)[0], 'trakt_seasons')
        self.assertEqual(self.render(self.source_page(6)).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows], ['Previous page', 'Synthetic title 100'])
        self.assertEqual(self.render(self.source(), widget=True).state, 'ready')
        self.assertEqual(len(self.rows), 101)
        self.assertFalse(any(item.label in {'Previous page', 'Next page'} for _, item, _ in self.rows))

    def test_paged_list_keeps_details_and_filter_context_scoped(self):
        _, params = routes.parse(urlsplit(self.source_page()).query)
        payload = self.library.widget_list_page(params['ref'], 1)
        target = routes.url('trakt_list_page', ref=params['ref'], page=1, filter='unwatched')
        with patch.object(self.library, 'widget_list_page', return_value=payload) as read:
            self.assertEqual(self.render(target).state, 'ready')
            read.assert_called_once_with(params['ref'], 1, movie_filter='unwatched')
        detail, item, folder = self.rows[0]
        self.assertFalse(folder)
        route, detail_params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_details')
        self.assertEqual(detail_params['filter'], 'unwatched')
        self.assertNotIn('page', detail_params)
        self.assertEqual(dict(item.actions)['Open paged list'], 'Container.Update(' + target + ')')
        next_route, next_params = routes.parse(urlsplit(self.rows[-1][0]).query)
        self.assertEqual(next_route, 'trakt_list_page')
        self.assertEqual(next_params, dict(params, filter='unwatched', page=2))

    def test_discovery_contexts_start_paged_and_keep_legacy_details(self):
        self.render(self.source_page())
        actions = dict(self.rows[0][1].actions)
        for label in ('Search this title (Trakt)', 'Find related movies (Trakt)'):
            target = actions[label][len('Container.Update('):-1]
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_discovery_page')
            self.assertEqual(params['page'], 1)
            self.assertNotIn('Synthetic', target)
            self.assertEqual(self.render(target).state, 'ready')
            self.assertEqual(len(self.rows), 21)
            self.assertEqual([item.label for _, item, _ in self.rows[:20]],
                             ['Result ' + str(i) for i in range(20)])
            next_target = self.rows[-1][0]
            self.assertEqual(self.render(next_target).state, 'ready')
            self.assertEqual(self.rows[0][1].label, 'Previous page')
            detail, item, folder = self.rows[1]
            self.assertEqual(item.label, 'Result 20')
            self.assertFalse(folder)
            detail_route, detail_params = routes.parse(urlsplit(detail).query)
            self.assertEqual(detail_route, 'trakt_discovery_details')
            self.assertNotIn('page', detail_params)
            self.assertEqual(self.render(detail).state, 'ready')
            legacy = routes.url('trakt_discovery', **{key: value for key, value in params.items() if key != 'page'})
            self.assertEqual(self.render(legacy).state, 'ready')
            self.assertEqual(len(self.rows), 41)

    def test_page_schema_rejects_noncanonical_values_before_reads(self):
        ref, item = 'a' * 64, 'b' * 64
        base = 'route=trakt_list_page&ref=' + ref + '&page='
        for value in ('', '0', '-1', '01', '501', '1.0', 'true', '1&page=2', '1&query=private'):
            with self.subTest(value=value):
                self.assertEqual(self.render('?' + base + value).state, 'failed')
        for page in (True, 0, 501, 1.0, '1'):
            with self.assertRaises(ValueError):
                routes.url('trakt_list_page', ref=ref, page=page)
        self.assertEqual(self.calls, [])
        params = dict(ref=ref, item=item, mode='search', page=500)
        self.assertEqual(routes.parse(urlsplit(routes.url('trakt_discovery_page', **params)).query),
                         ('trakt_discovery_page', params))
        for target in (routes.url('trakt_browse_sources'), routes.url('trakt_discovery_page', **params)):
            with self.assertRaises(ValueError):
                preview_routes.parse(urlsplit(target).query)
        for query in ('route=trakt_list&ref=' + ref + '&page=1',
                      'route=trakt_browse_sources&page=1'):
            with self.assertRaises(ValueError):
                routes.parse(query)

    def test_empty_missing_page_offline_and_authorization_are_distinct(self):
        first, later = self.source_page(), self.source_page(2)
        self.items = []
        self.library = self.reopen()
        self.assertEqual(self.render(first).state, 'empty')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(True, False)])
        self.assertEqual(self.render(later).state, 'page_unavailable')
        self.assertIn('Open the first page', self.categories[-1])
        self.assertEqual(self.ends, [(False, False)])
        def offline(path):
            raise ApiError('transport')
        self.intercept = offline
        self.library = self.reopen()
        self.assertEqual(self.render(first).state, 'offline')
        self.assertEqual(self.rows, [])
        self.store.disconnect()
        self.assertEqual(self.render(first).state, 'authorization_needed')

    def test_guard_or_cancel_during_navigation_staging_prevents_rows(self):
        first = self.source_page()
        constructed = []
        def changed():
            constructed.append(True)
            if len(constructed) == 21:
                self.library.select_lists([])
        self.on_item = changed
        self.assertEqual(self.render(first).state, 'changed')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.calls.clear()
        self.abort = True
        self.assertEqual(self.render(first).state, 'cancelled')
        self.assertEqual(self.calls, [])

    def test_inconsistent_page_payload_never_emits_navigation_or_content(self):
        target = self.source_page()
        _, params = routes.parse(urlsplit(target).query)
        payload = self.library.widget_list_page(params['ref'], 1)
        for field, value in [('page', 2), ('page_count', 5), ('total_items', 19),
                             ('page_size', 10), ('page', True)]:
            with self.subTest(field=field), patch.object(self.library, 'widget_list_page',
                                                        return_value=dict(payload, **{field: value})):
                self.assertEqual(self.render(target).state, 'failed')
                self.assertEqual(self.rows, [])
                self.assertEqual(self.ends, [(False, False)])


if __name__ == '__main__':
    unittest.main()
