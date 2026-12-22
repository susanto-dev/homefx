"""Combined movie widgets use synthetic responses and temporary profiles."""
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import routes as preview_routes
from resources.lib import trakt_widget_routes as routes
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


class CombinedMoviesUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addon = 'plugin.video.homefx.development'
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self, addon_id=self.addon)
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': 'Movie ' + str(ident),
                       'released': date}} for ident, date in
                      [(10, '2020-01-01'), (11, '2099-01-01'), (12, '2020-01-01'), (13, None)]]
        self.intercept = self.reply

    def reply(self, path):
        if path == '/users/me/watched/movies':
            return Response(200, body=[{'plays': 1, 'movie': {'ids': {'trakt': 12}}}])
        if path.startswith('/sync/playback?'):
            return Response(200, body=[{'type': 'movie', 'movie': {'ids': {'trakt': 10}},
                'progress': 42, 'paused_at': '2020-03-01T12:00:00Z'}])
        if '/lists/1/items?' in path:
            query = parse_qs(urlsplit(path).query)
            page, limit = int(query['page'][0]), int(query['limit'][0])
            return Response(200, headers={'x-pagination-page': str(page),
                'x-pagination-page-count': str((len(self.items) + limit - 1) // limit)},
                body=self.items[(page - 1) * limit:page * limit])
        return None

    def choices(self):
        menu = routes.url('trakt_widget_menu', addon_id=self.addon)
        self.assertEqual(self.render(menu, widget=True).state, 'ready')
        target, item, folder = self.rows[6]
        self.assertEqual(item.label, 'Movies across selected lists (reads Trakt history)')
        self.assertTrue(folder)
        self.assertEqual(target, routes.url('trakt_combined_sources', addon_id=self.addon))
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows], list(routes.MOVIE_FILTERS.values()))
        for url, item, folder in self.rows:
            self.assertTrue(folder)
            _, scope = routes.parse(urlsplit(url).query)
            page = routes.url('trakt_combined_page', addon_id=self.addon, **scope, page=1)
            self.assertEqual(item.actions, [('Open paged list', 'Container.Update(' + page + ')')])
        return dict(zip(routes.MOVIE_FILTERS, (url for url, _, _ in self.rows), strict=True))

    def test_one_account_picker_then_eight_nonmodal_filtered_movie_widgets(self):
        choices = self.choices()
        self.assertTrue(all(path == '/users/settings' for path in self.calls))
        self.items.append({'type': 'movie', 'movie': {'ids': {'trakt': 14}, 'title': 'Movie 14',
                                                        'released': '2020-01-02'}})
        expected = {'all': [10, 14, 11, 13, 12], 'unwatched': [10, 14, 11, 13],
                    'released_unwatched': [10, 14], 'unfinished': [10], 'upcoming': [11],
                    'watched': [12], 'released_no_pause': [14], 'undated_unwatched': [13]}
        refs = set()
        for mode, target in choices.items():
            with self.subTest(mode=mode):
                route, params = routes.parse(urlsplit(target).query)
                self.assertEqual(route, 'trakt_combined_movies')
                self.assertEqual(params['filter'], mode)
                refs.add(params['ref'])
                self.assertEqual(self.render(target, widget=True).state, 'ready')
                self.assertEqual([item.label for _, item, _ in self.rows],
                                 ['Movie ' + str(ident) for ident in expected[mode]])
                self.assertTrue(all(not folder for _, _, folder in self.rows))
                self.assertIn(routes.MOVIE_FILTERS[mode] + ' — across selected lists', self.categories[-1])
                self.assertEqual(self.ends, [(True, False)])
        self.assertEqual(len(refs), 1)
        self.assertEqual(self.events, [])

    def test_no_partial_pause_requires_complete_read_then_recovers_in_both_scopes(self):
        combined = self.choices()['released_no_pause']
        ref = self.library.widget_sources()['items'][0]['ref']
        single = routes.url('trakt_list', ref=ref, filter='released_no_pause', addon_id=self.addon)
        for target in (single, combined):
            for response in (Response(503), Response(200, headers={'x-pagination-page': '2'}, body=[])):
                self.intercept = lambda path: response if path.startswith('/sync/playback?') else self.reply(path)
                self.library = self.reopen()
                self.assertNotIn(self.render(target, widget=True).state, ('ready', 'empty'))
                self.assertEqual(self.rows, [])
                self.assertEqual(self.ends, [(False, False)])
            self.intercept = lambda path: Response(200, body=[]) if path.startswith('/sync/playback?') else self.reply(path)
            self.library = self.reopen()
            self.assertEqual(self.render(target, widget=True).state, 'ready')
            self.assertEqual([item.label for _, item, _ in self.rows], ['Movie 10'])

    def test_details_are_filter_scoped_and_never_open_during_widget_rendering(self):
        target = self.choices()['unfinished']
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        detail, item, _ = self.rows[0]
        route, scope = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_combined_details')
        self.assertEqual(scope['filter'], 'unfinished')
        self.assertEqual(item.tag.values['type'], 'movie')
        self.assertIn('Unfinished progress: 42%', item.tag.values['plot'])
        self.assertEqual(self.render(detail, widget=True).state, 'failed')
        self.assertEqual(self.details, [])
        self.assertEqual(self.events, [])
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertEqual(self.details[-1][0], 'Movie 10')
        self.assertIn('No playable source or playback action.', self.details[-1][1])
        changed = routes.url(route, addon_id=self.addon, **dict(scope, filter='upcoming'))
        self.assertEqual(self.render(changed).state, 'unavailable')
        self.assertEqual(self.details[-1][0], 'HomeFX')

    def test_shortcuts_retain_combined_filter_and_identity_without_list_actions(self):
        target = self.choices()['unwatched']
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': i}, 'title': 'Title ' + str(i)}}
                      for i in range(100, 221)]
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual(len(self.rows), 121)
        _, scope = routes.parse(urlsplit(target).query)

        def page(number):
            return routes.url('trakt_combined_page', addon_id=self.addon, **scope, page=number)

        actions = [('Open paged list', 'Container.Update(' + page(1) + ')')]
        self.assertTrue(all(item.actions == actions for _, item, _ in self.rows))
        saved_detail = self.rows[-1][0]
        self.library = self.reopen()
        self.assertEqual(self.render(page(1)).state, 'ready')
        self.assertEqual(self.rows[-1][0], page(2))
        self.assertEqual(self.rows[-1][1].actions, [('Forward 5 pages', 'Container.Update(' + page(6) + ')'),
                                                   ('Last page', 'Container.Update(' + page(7) + ')')])
        self.assertEqual(self.render(page(7)).state, 'ready')
        self.assertIn('Page 7 of 7', self.categories[-1])
        self.assertEqual(self.rows[0][1].actions, [('Back 5 pages', 'Container.Update(' + page(2) + ')'),
                                                  ('First page', 'Container.Update(' + page(1) + ')')])
        self.assertEqual(self.rows[1][0], saved_detail)
        self.assertEqual(self.rows[1][1].actions, actions)

    def test_cancel_changed_selection_and_limit_fail_without_submission(self):
        target = self.choices()['all']
        self.abort = True
        self.calls.clear()
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(self.calls, [])
        self.abort = False
        with patch.object(self.library, 'widget_combined_movies', side_effect=ApiError('combined_movies_limit')):
            self.assertEqual(self.render(target, widget=True).state, 'combined_movies_limit')
        self.assertIn('5 selected lists and 10,000 unique movies', self.categories[-1])
        self.assertIn('Use Movie progress for one list', self.categories[-1])
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.on_item = lambda: self.library.select_lists([])
        self.assertEqual(self.render(target, widget=True).state, 'changed')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.assertEqual(self.events, [])

    def test_scope_required_and_public_preview_excluded(self):
        params = {'ref': 'a' * 64, 'filter': 'all'}
        for route, fields in [('trakt_combined_sources', {}), ('trakt_combined_movies', params),
                              ('trakt_combined_page', dict(params, page=1)),
                              ('trakt_combined_details', dict(params, item='b' * 64))]:
            valid = routes.url(route, addon_id=self.addon, **fields)
            with self.assertRaises(ValueError):
                preview_routes.parse(urlsplit(valid).query)
            invalid = [valid + '&mode=search', valid + '&filter=all']
            if fields:
                invalid.extend([valid.replace('&filter=all', ''), valid.replace('filter=all', 'filter=bad'),
                                valid.replace(params['ref'], '1')])
            for target in invalid:
                self.assertEqual(self.render(target).state, 'failed')
        self.assertEqual(self.calls, [])
