"""Selected-title discovery UI checks using synthetic service responses only."""
import unittest
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_auth import TokenSet
from resources.lib.trakt_client import ApiError, Response
from resources.lib import trakt_widget_routes as routes


class TitleDiscoveryUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.results = [ {'ids': {'trakt': 42}, 'title': '[B]Result first[/B]', 'year': 2026},
                         {'ids': {'trakt': 41}, 'title': 'Result second', 'year': 2025} ]
        self.intercept = self.responses

    def responses(self, path):
        if path.startswith('/search/'):
            kind = path.split('/')[2].split('?')[0]
            return Response(200, body=[{'type': kind, kind: row} for row in self.results])
        if path.startswith('/movies/10/related?'):
            return Response(200, body=self.results)
        if path.startswith(('/sync/', '/shows/')):
            raise AssertionError('Discovery must not read watched progress or seasons')
        return None

    def action(self, index=0, mode='search'):
        self.assertEqual(self.render(self.source()).state, 'ready')
        label = 'Search this title (Trakt)' if mode == 'search' else 'Find related movies (Trakt)'
        command = dict(self.rows[index][1].actions)[label]
        self.assertTrue(command.startswith('Container.Update('))
        return command[len('Container.Update('):-1]

    def test_list_actions_have_opaque_routes_and_movie_only_related(self):
        source = self.source()
        target = self.action()
        route, params = routes.parse(urlsplit(target).query)
        self.assertEqual(route, 'trakt_discovery_page')
        self.assertEqual(params['mode'], 'search')
        self.assertNotIn('Synthetic', target)
        self.assertEqual(set(params), {'ref', 'item', 'mode', 'page'})
        movie, show = [row[1] for row in self.rows]
        self.assertIn('Find related movies (Trakt)', dict(movie.actions))
        self.assertNotIn('Find related movies (Trakt)', dict(show.actions))
        self.assertIn('Aired unwatched episodes — all regular seasons', dict(show.actions))
        self.assertEqual(dict(show.actions)['Open full list'], 'Container.Update(' + source + ')')
        _, source_params = routes.parse(urlsplit(source).query)
        self.assertEqual(self.render(routes.url('trakt_shows', **source_params)).state, 'ready')
        self.assertIn('Search this title (Trakt)', dict(self.rows[0][1].actions))
        self.assertNotIn('Find related movies (Trakt)', dict(self.rows[0][1].actions))

    def test_search_and_related_results_preserve_relevance_and_open_metadata_only(self):
        for index, mode in [(0, 'search'), (0, 'related'), (1, 'search')]:
            with self.subTest(index=index, mode=mode):
                target = self.action(index, mode)
                _, source_params = routes.parse(urlsplit(target).query)
                self.assertEqual(self.render(target).state, 'ready')
                self.assertEqual([row[1].label for row in self.rows], ['(B)Result first(/B)', 'Result second'])
                self.assertIn('Trakt relevance order', self.categories[-1])
                for detail, item, folder in self.rows:
                    self.assertFalse(folder)
                    route, params = routes.parse(urlsplit(detail).query)
                    self.assertEqual(route, 'trakt_discovery_details')
                    self.assertEqual({key: params[key] for key in source_params if key != 'page'},
                                     {key: value for key, value in source_params.items() if key != 'page'})
                    self.assertEqual(len(params['result']), 64)
                    self.assertNotEqual(params['result'], params['item'])
                    self.assertNotIn('playcount', item.tag.values)
                    self.assertIn('Watch status: unknown', item.tag.values['plot'])
                    self.assertIn('Release/air date: unknown', item.tag.values['plot'])
                    expected_actions = []
                    if index == 1:
                        expected_actions.append(('Browse seasons (reads Trakt history)', 'Container.Update(' +
                            routes.url('trakt_discovery_seasons', **params) + ')'))
                    expected_actions.append(('Open source list', 'Container.Update(' +
                        routes.url('trakt_list', ref=source_params['ref']) + ')'))
                    self.assertEqual(item.actions, expected_actions)
                detail = self.rows[0][0]
                self.assertEqual(self.render(detail).state, 'ready')
                self.assertIn('Metadata only. No playable source or playback action.', self.details[-1][1])
                self.assertIn('Watch status: unknown', self.details[-1][1])
                count = len(self.details)
                self.assertEqual(self.render(detail, widget=True).state, 'failed')
                self.assertEqual(len(self.details), count)

    def test_invalid_queries_are_rejected_before_reads(self):
        ref, item, result = 'a' * 64, 'b' * 64, 'c' * 64
        base = 'route=trakt_discovery&ref=' + ref + '&item=' + item
        queries = [base, base + '&mode=all', base + '&mode=search&query=title',
                   base + '&mode=search&mode=related', base.replace(item, '20') + '&mode=search',
                   base.replace('trakt_discovery', 'trakt_discovery_details') + '&mode=search&result=42',
                   base.replace('trakt_discovery', 'trakt_discovery_details') + '&mode=search&result=' + result.upper()]
        for query in queries:
            self.assertEqual(self.render('?' + query).state, 'failed')
        self.assertEqual(self.calls, [])
        params = dict(ref=ref, item=item, mode='related', result=result)
        self.assertEqual(routes.parse(urlsplit(routes.url('trakt_discovery_details', **params)).query),
                         ('trakt_discovery_details', params))

    def test_show_related_is_rejected_without_discovery_request(self):
        target = self.action(index=1).replace('mode=search', 'mode=related')
        self.calls.clear()
        self.assertNotIn(self.render(target).state, {'ready', 'empty', 'partial'})
        self.assertFalse(any(path.startswith(('/search/', '/movies/')) for path in self.calls))
        self.assertEqual(self.rows, [])

    def test_empty_offline_authorization_and_loading_states(self):
        target = self.action()
        self.results = []
        self.assertEqual(self.render(target).state, 'empty')
        self.assertEqual(self.ends, [(True, False)])
        self.assertTrue(any(event[0] == 'loading' for event in self.events))
        def offline(path):
            raise ApiError('transport')
        self.intercept = offline
        self.library = self.reopen()
        self.assertEqual(self.render(target).state, 'offline')
        self.assertEqual(self.ends, [(False, False)])
        self.store.disconnect()
        self.assertEqual(self.render(target).state, 'authorization_needed')
        self.assertEqual(self.rows, [])

    def test_cancel_and_disconnect_during_staging_prevent_submission(self):
        target = self.action()
        self.on_item = self.store.disconnect
        self.assertNotIn(self.render(target).state, {'ready', 'empty', 'partial'})
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.calls.clear()
        self.abort = True
        self.assertEqual(self.render(target).state, 'cancelled')
        self.assertEqual(self.calls, [])

    def test_detail_revalidates_results_selection_and_account(self):
        target = self.action()
        self.assertEqual(self.render(target).state, 'ready')
        detail = self.rows[0][0]
        self.results = []
        self.library = self.reopen()
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.assertNotIn('Result first', self.details[-1][1])
        self.library.select_lists([])
        self.assertEqual(self.render(target).state, 'unavailable')
        self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
        self.library = self.reopen()
        self.assertNotIn(self.render(target).state, {'ready', 'empty', 'partial'})
        self.assertEqual(self.rows, [])

    def test_deselect_on_progress_close_blocks_discovery_details(self):
        target = self.action()
        self.assertEqual(self.render(target).state, 'ready')
        detail = self.rows[0][0]
        self.on_close = lambda: self.library.select_lists([])
        self.assertNotIn(self.render(detail).state, {'ready', 'empty', 'partial'})
        self.assertNotIn('Result first', self.details[-1][1])
