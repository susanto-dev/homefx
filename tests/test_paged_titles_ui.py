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
        self.assertEqual(navigation.actions, [('Last page', 'Container.Update(' + self.source_page(6) + ')')])
        self.assertTrue(folder)
        self.assertEqual(navigation.tag.values, {})
        self.assertEqual(self.render(next_page).state, 'ready')
        self.assertEqual(len(self.rows), 22)
        self.assertEqual(self.rows[0][1].label, 'Previous page')
        self.assertEqual(self.rows[0][1].actions, [])
        self.assertEqual(self.rows[0][0], first)
        self.assertEqual(self.rows[1][1].label, 'Synthetic show')
        self.assertTrue(self.rows[1][2])
        self.assertEqual(routes.parse(urlsplit(self.rows[1][0]).query)[0], 'trakt_seasons')
        self.assertEqual(self.render(self.source_page(6)).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows], ['Previous page', 'Synthetic title 100'])
        self.assertEqual(self.rows[0][1].actions, [('First page', 'Container.Update(' + first + ')')])
        self.assertEqual(self.render(self.source(), widget=True).state, 'ready')
        self.assertEqual(len(self.rows), 101)
        self.assertFalse(any(item.label in {'Previous page', 'Next page'} for _, item, _ in self.rows))
        self.assertFalse(any('pages' in label or label in {'First page', 'Last page'}
                             for _, item, _ in self.rows for label, _ in item.actions))

    def test_widget_builds_list_shortcuts_once_per_render_and_keeps_title_links_distinct(self):
        ref = self.library.widget_sources()['items'][0]['ref']
        full = routes.url('trakt_list', ref=ref)
        page = routes.url('trakt_list_page', ref=ref, page=1)
        for _ in range(2):
            self.library = self.reopen()
            self.calls.clear()
            with patch.object(self.ui, '_url', wraps=self.ui._url) as issue:
                self.assertEqual(self.render(full, widget=True).state, 'ready')
            issued = [entry.args[0] for entry in issue.call_args_list]
            self.assertEqual(issued.count('trakt_list'), 1)
            self.assertEqual(issued.count('trakt_list_page'), 1)
            self.assertEqual(sum('/items?' in path for path in self.calls), 2)
            self.assertEqual(len(self.rows), 101)
            self.assertEqual(len({target for target, _, _ in self.rows}), 101)
            for target, item, folder in self.rows:
                route, scope = routes.parse(urlsplit(target).query)
                self.assertEqual(route, 'trakt_seasons' if folder else 'trakt_details')
                actions = dict(item.actions)
                self.assertEqual(actions['Open paged list'], 'Container.Update(' + page + ')')
                self.assertEqual(actions['Open full list'], 'Container.Update(' + full + ')')
                search = routes.url('trakt_discovery_page', **scope, mode='search', page=1)
                self.assertEqual(actions['Search this title (Trakt)'], 'Container.Update(' + search + ')')

    def test_long_filtered_list_shortcuts_preserve_filter_and_do_not_prefetch(self):
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': 1000 + i},
                       'title': 'Movie ' + str(i)}} for i in range(261)]

        def unwatched(path):
            if path == '/users/me/watched/movies' or path.startswith('/sync/playback?'):
                return Response(200, body=[])
            return self.response(path)

        self.intercept = unwatched
        ref = self.library.widget_sources()['items'][0]['ref']
        def page(number):
            return routes.url('trakt_list_page', ref=ref, page=number, filter='unwatched')

        self.calls.clear()
        self.assertEqual(self.render(page(7)).state, 'ready')
        self.assertEqual(self.calls.count('/users/me/watched/movies'), 1)
        self.assertEqual(len(self.rows), 22)
        full = routes.url('trakt_list', ref=ref)
        for _, item, _ in self.rows[1:-1]:
            actions = dict(item.actions)
            self.assertEqual(actions['Open paged list'], 'Container.Update(' + page(1) + ')')
            self.assertEqual(actions['Open full list'], 'Container.Update(' + full + ')')
        previous, following = self.rows[0][1], self.rows[-1][1]
        self.assertEqual(previous.actions, [('Back 5 pages', 'Container.Update(' + page(2) + ')'),
                                            ('First page', 'Container.Update(' + page(1) + ')')])
        self.assertEqual(following.actions, [('Forward 5 pages', 'Container.Update(' + page(12) + ')'),
                                             ('Last page', 'Container.Update(' + page(14) + ')')])
        saved = dict(following.actions)['Forward 5 pages'][len('Container.Update('):-1]
        self.library = self.reopen()
        self.assertEqual(self.render(saved).state, 'ready')
        self.assertEqual(self.rows[1][1].label, 'Movie 220')
        self.assertEqual(self.rows[-1][1].actions, [('Last page', 'Container.Update(' + page(14) + ')')])

    def test_saved_last_page_tracks_position_but_details_follow_movie_identity(self):
        last = self.source_page(6)
        self.assertEqual(self.render(last).state, 'ready')
        detail = self.rows[1][0]
        self.assertEqual(self.rows[1][1].label, 'Synthetic title 100')

        self.items.insert(0, self.items.pop())
        self.library = self.reopen()
        self.assertEqual(self.render(last).state, 'ready')
        self.assertEqual(self.rows[1][1].label, 'Synthetic title 99')
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertEqual(self.details[-1][0], 'Synthetic title 100')

        self.items.pop(0)
        self.library = self.reopen()
        self.assertEqual(self.render(last).state, 'page_unavailable')
        self.assertEqual(self.rows, [])
        result = self.render(detail)
        self.assertEqual(result.state, 'unavailable')
        self.assertEqual(self.details[-1], ('HomeFX', result.message))

    def test_saved_discovery_detail_rechecks_result_and_source_membership(self):
        self.assertEqual(self.render(self.source_page()).state, 'ready')
        action = dict(self.rows[0][1].actions)['Find related movies (Trakt)']
        self.assertEqual(self.render(action[len('Container.Update('):-1]).state, 'ready')
        second = self.rows[-1][0]
        self.assertEqual(self.render(second).state, 'ready')
        detail = self.rows[1][0]
        self.assertEqual(self.rows[1][1].label, 'Result 20')

        self.results.insert(0, self.results.pop(20))
        self.library = self.reopen()
        self.assertEqual(self.render(second).state, 'ready')
        self.assertEqual(self.rows[1][1].label, 'Result 19')
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertEqual(self.details[-1][0], 'Result 20')

        moved = self.results.pop(0)
        self.library = self.reopen()
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.results.insert(0, moved)
        self.items.pop(0)
        self.library = self.reopen()
        self.calls.clear()
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.assertFalse(any('/related?' in path for path in self.calls))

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
            last = routes.url(route, **dict(params, page=3))
            self.assertEqual(self.rows[-1][1].actions, [('Last page', 'Container.Update(' + last + ')')])
            next_target = self.rows[-1][0]
            self.assertEqual(self.render(next_target).state, 'ready')
            self.assertEqual(self.rows[0][1].label, 'Previous page')
            self.assertEqual(self.rows[0][1].actions, [])
            self.assertEqual(self.rows[-1][1].actions, [])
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
