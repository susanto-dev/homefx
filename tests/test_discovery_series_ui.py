"""Discovered-show browsing keeps source/result scope with fabricated responses."""
from datetime import datetime, timezone
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import trakt_views
from resources.lib import trakt_widget_routes as routes
from resources.lib import routes as preview_routes
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


class DiscoverySeriesUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.results = [{'ids': {'trakt': 31, 'tmdb': 531}, 'title': 'Discovered show'}]
        self.episodes = [self.episode(number) for number in range(1, 5)]
        self.intercept = self.response
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self,
                                    addon_id='plugin.video.homefx.development')
        fixed = patch.object(trakt_views, '_now', return_value=datetime(2026, 11, 30, tzinfo=timezone.utc))
        fixed.start()
        self.addCleanup(fixed.stop)

    @staticmethod
    def episode(number):
        return {'ids': {'trakt': 3100 + number}, 'season': 1, 'number': number,
                'title': 'Discovered episode ' + str(number),
                'first_aired': '2027-01-01T00:00:00Z' if number == 3 else '2020-01-01T00:00:00Z'}

    def response(self, path):
        if path.startswith('/search/'):
            kind = urlsplit(path).path.split('/')[2]
            return Response(200, body=[{'type': kind, kind: row} for row in self.results])
        if path == '/shows/31/seasons?extended=full':
            return Response(200, body=[{'number': 0, 'ids': {'trakt': 310}, 'episode_count': 1},
                {'number': 1, 'ids': {'trakt': 311}, 'episode_count': len(self.episodes)}])
        if path == '/shows/31/seasons/1?extended=full':
            return Response(200, body=self.episodes)
        if path.startswith('/shows/31/progress/watched?'):
            return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                {'number': 1, 'completed': True}, {'number': 2, 'completed': False},
                {'number': 3, 'completed': False}]}]})
        if path.startswith('/sync/playback?'):
            return Response(200, body=[{'type': 'episode', 'progress': 35,
                'paused_at': '2026-11-29T00:00:00Z', 'show': {'ids': {'trakt': 31}},
                'episode': self.episode(2)}])
        if path.startswith('/shows/'):
            raise AssertionError('Wrong show or special-season metadata requested')
        return None

    def url(self, route, **params):
        return routes.url(route, addon_id='plugin.video.homefx.development', **params)

    @staticmethod
    def command_target(command):
        return command[len('Container.Update('):-1]

    def discovery(self, kind='show', paged=True):
        ref = self.library.widget_sources()['items'][0]['ref']
        source = next(row for row in self.library.widget_list(ref)['items'] if row['kind'] == kind)
        return self.url('trakt_discovery_page' if paged else 'trakt_discovery',
                        ref=ref, item=source['item_ref'], mode='search', **({'page': 1} if paged else {}))

    def seasons(self):
        self.assertEqual(self.render(self.discovery(), widget=True).state, 'ready')
        return self.command_target(dict(self.rows[0][1].actions)['Browse seasons (reads Trakt history)'])

    def test_show_only_context_keeps_click_metadata_and_no_eager_history(self):
        for paged in (False, True):
            for kind in ('movie', 'show'):
                with self.subTest(paged=paged, kind=kind):
                    target = self.discovery(kind, paged)
                    self.calls.clear()
                    self.assertEqual(self.render(target, widget=True).state, 'ready')
                    detail, item, folder = self.rows[0]
                    self.assertFalse(folder)
                    self.assertEqual(routes.parse(urlsplit(detail).query)[0], 'trakt_discovery_details')
                    self.assertEqual('Browse seasons (reads Trakt history)' in dict(item.actions), kind == 'show')
                    self.assertFalse(any(path.startswith(('/shows/', '/sync/')) for path in self.calls))
        self.assertEqual(self.events, [])

    def test_seasons_episodes_filters_and_details_use_discovered_identity(self):
        seasons = self.seasons()
        _, scope = routes.parse(urlsplit(seasons).query)
        self.assertEqual(set(scope), {'ref', 'item', 'mode', 'result'})
        self.assertNotEqual(scope['result'], scope['item'])
        self.assertEqual(self.render(seasons, widget=True).state, 'ready')
        target, item, folder = self.rows[0]
        self.assertTrue(folder)
        self.assertEqual(item.label, 'Season 1')
        self.assertEqual(item.tag.values['ids'], ({'tvshow.trakt': '31'}, 'tvshow.trakt'))
        self.assertEqual(item.tag.values['show_title'], 'Discovered show')
        self.assertIn('Total episodes: 4', item.tag.values['plot'])
        self.assertIn('Unknown watched status: 1', item.tag.values['plot'])
        self.assertNotIn('Aired unwatched episodes — all regular seasons', dict(item.actions))
        route, params = routes.parse(urlsplit(target).query)
        self.assertEqual((route, params), ('trakt_discovery_episodes', dict(scope, season=1)))
        for label, mode in [('All episodes in this season', 'all'),
                            ('Aired unwatched episodes in this season', 'aired_unwatched')]:
            parsed = routes.parse(urlsplit(self.command_target(dict(item.actions)[label])).query)
            self.assertEqual(parsed, ('trakt_discovery_episodes', dict(scope, season=1, filter=mode)))
        fallback = self.command_target(dict(item.actions)['Open search results'])
        self.assertEqual(routes.parse(urlsplit(fallback).query), ('trakt_discovery_page',
            dict(ref=scope['ref'], item=scope['item'], mode=scope['mode'], page=1)))
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual(len(self.rows), 4)
        self.assertEqual([row[1].tag.values.get('playcount') for row in self.rows], [1, 0, 0, None])
        filtered = self.command_target(dict(self.rows[1][1].actions)['Aired unwatched episodes in this season'])
        self.assertEqual(self.render(filtered, widget=True).state, 'ready')
        self.assertEqual(len(self.rows), 1)
        detail, episode, folder = self.rows[0]
        self.assertFalse(folder)
        self.assertEqual(episode.label, 'Discovered show — S1E2 — Discovered episode 2')
        self.assertEqual(episode.tag.values['title'], episode.label)
        self.assertEqual(episode.tag.values['ids'],
                         ({'trakt': '3102', 'tvshow.trakt': '31'}, 'trakt'))
        self.assertIn('Unfinished progress: 35%', episode.tag.values['plot'])
        self.assertEqual(routes.parse(urlsplit(detail).query),
                         ('trakt_discovery_episode_details', dict(scope, season=1, episode=2)))
        self.assertEqual(self.events, [])
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertEqual(self.details[-1][0], 'Discovered show — S1E2 — Discovered episode 2')
        self.assertIn('No playable source or playback action', self.details[-1][1])
        self.assertFalse(any(path.startswith('/shows/20/') for path in self.calls))

    def test_missing_parent_title_keeps_episode_coordinates_in_tile_and_details(self):
        self.assertEqual(self.render(self.seasons(), widget=True).state, 'ready')
        episodes = self.library.widget_discovery_episodes

        def without_title(*args, **kwargs):
            result = episodes(*args, **kwargs)
            for row in result['items']:
                row.pop('show_title')
            return result

        with patch.object(self.library, 'widget_discovery_episodes', without_title):
            self.assertEqual(self.render(self.rows[0][0], widget=True).state, 'ready')
            detail, episode, _ = self.rows[0]
            self.assertEqual(episode.label, 'S1E1 — Discovered episode 1')
            self.assertNotIn('show_title', episode.tag.values)
            self.assertEqual(self.render(detail).state, 'ready')
            self.assertEqual(self.details[-1][0], episode.label)

    def test_exact_seven_field_schemas_bounds_and_old_routes_remain_strict(self):
        scope = dict(ref='a' * 64, item='b' * 64, mode='search', result='c' * 64)
        for name, params in [('trakt_discovery_seasons', scope),
            ('trakt_discovery_episodes', dict(scope, season=10000, filter='aired_unwatched')),
            ('trakt_discovery_episode_details', dict(scope, season=10000, episode=10000))]:
            query = urlsplit(self.url(name, **params)).query
            self.assertLess(len(query), 512)
            self.assertEqual(routes.parse(query), (name, params))
            with self.assertRaises(ValueError):
                preview_routes.parse(query)
        base = urlsplit(self.url('trakt_discovery_episodes', **scope, season=1)).query
        invalid = [base + '&filter=upcoming', base + '&filter=all&filter=all',
                   base + '&episode=1', base + '&page=1', base.replace('season=1', 'season=0'),
                   base.replace('season=1', 'season=01'), base.replace('season=1', 'season=1.0'),
                   base.replace('season=1', 'season=10001'), base + '&token=private',
                   'route=trakt_episodes&ref=' + scope['ref'] + '&item=' + scope['item'] +
                   '&season=1&mode=search&result=' + scope['result']]
        for query in invalid:
            with self.subTest(query=query):
                self.assertEqual(self.render('?' + query, widget=True).state, 'failed')
        self.assertEqual(self.calls, [])
        for season in (0, True, 1.0, '1'):
            with self.assertRaises(ValueError):
                self.url('trakt_discovery_episodes', **scope, season=season)
        self.assertEqual(routes.parse(urlsplit(self.url('trakt_episodes',
            ref=scope['ref'], item=scope['item'], season=0)).query)[1]['season'], 0)
        self.assertIsInstance(routes.DETAIL_ROUTES, frozenset)
        self.assertIn('trakt_discovery_episode_details', routes.DETAIL_ROUTES)

    def test_missing_result_and_network_failure_are_not_successful_empty(self):
        target = self.seasons()
        self.results = []
        self.library = self.reopen()
        self.assertEqual(self.render(target, widget=True).state, 'unavailable')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.results = [{'ids': {'trakt': 31}, 'title': 'Discovered show'}]
        original = self.response
        def offline(path):
            if path.startswith('/shows/31/'):
                raise ApiError('transport')
            return original(path)
        self.intercept = offline
        self.library = self.reopen()
        self.assertEqual(self.render(target, widget=True).state, 'offline')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.events, [])
        self.store.disconnect()
        self.assertEqual(self.render(target, widget=True).state, 'authorization_needed')

    def test_deselection_during_staging_and_cancel_block_directory_submission(self):
        target = self.seasons()
        self.on_item = lambda: self.library.select_lists([])
        self.assertEqual(self.render(target, widget=True).state, 'changed')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.calls.clear()
        self.abort = True
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.events, [])

    def test_late_detail_guard_and_widget_detail_rejection_never_show_private_rows(self):
        self.render(self.seasons(), widget=True)
        self.render(self.rows[0][0], widget=True)
        detail = self.rows[0][0]
        self.calls.clear()
        self.assertEqual(self.render(detail, widget=True).state, 'failed')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.details, [])
        self.on_close = lambda: self.library.select_lists([])
        self.assertEqual(self.render(detail).state, 'changed')
        self.assertNotIn('Discovered episode', self.details[-1][1])


if __name__ == '__main__':
    unittest.main()
