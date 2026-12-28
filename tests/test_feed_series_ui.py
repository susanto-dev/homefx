"""Feed-to-series navigation with synthetic read responses and private stores."""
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


class FeedSeriesUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.intercept = self.response
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self,
                                    addon_id='plugin.video.homefx.development')
        fixed = patch.object(trakt_views, '_now', return_value=datetime(2026, 11, 30, tzinfo=timezone.utc))
        fixed.start()
        self.addCleanup(fixed.stop)

    @staticmethod
    def episode(show, number):
        return {'ids': {'trakt': show * 100 + number}, 'season': 1, 'number': number,
                'title': 'Episode ' + str(number),
                'first_aired': '2026-12-01T00:00:00Z' if number == 3 else '2020-01-01T00:00:00Z'}

    def response(self, path):
        if path.startswith('/sync/playback?'):
            return Response(200, body=[{'type': 'episode', 'progress': 35,
                'paused_at': '2026-11-29T00:00:00Z', 'show': {'ids': {'trakt': 31}},
                'episode': self.episode(31, 2)}, {'type': 'movie', 'progress': 40,
                'paused_at': '2026-11-28T00:00:00Z', 'movie': {'ids': {'trakt': 10}}}])
        if path == '/users/me/watched/movies':
            return Response(200, body=[])
        if path == '/movies/10?extended=full':
            return Response(200, body={'ids': {'trakt': 10}, 'title': 'Movie', 'released': '2020-01-01'})
        if path.startswith('/calendars/my/shows/'):
            return Response(200, body=[{'first_aired': '2026-12-01T00:00:00Z',
                'show': {'ids': {'trakt': 31}, 'title': 'Calendar show'}, 'episode': self.episode(31, 3)}])
        for show in (20, 31):
            if path == '/shows/' + str(show) + '/seasons?extended=full':
                return Response(200, body=[{'number': 1, 'ids': {'trakt': show * 10}, 'episode_count': 3}])
            if path == '/shows/' + str(show) + '/seasons/1?extended=full':
                return Response(200, body=[self.episode(show, number) for number in (1, 2, 3)])
            if path.startswith('/shows/' + str(show) + '/progress/watched?'):
                return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                    {'number': number, 'completed': number == 1} for number in (1, 2, 3)]}]})
        if path == '/shows/31/seasons/1/episodes/2?extended=full':
            return Response(200, body=self.episode(31, 2))
        return None

    def url(self, route, **params):
        return routes.url(route, addon_id='plugin.video.homefx.development', **params)

    @staticmethod
    def target(command):
        return command[len('Container.Update('):-1]

    def feed(self, name):
        self.library = self.reopen()
        self.assertEqual(self.render(self.url('trakt_' + name + '_sources'), widget=True).state, 'ready')
        target = self.rows[0][0]
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        return target

    def season_target(self, name):
        self.feed(name)
        episode = next(item for _, item, _ in self.rows if item.tag.values['type'] == 'episode')
        return self.target(dict(episode.actions)['Browse seasons (reads Trakt history)'])

    def test_three_feed_actions_keep_metadata_clicks_and_movie_has_no_series_action(self):
        for name in ('continue', 'next', 'calendar'):
            with self.subTest(feed=name):
                self.feed(name)
                for target, item, folder in self.rows:
                    self.assertFalse(folder)
                    route, detail = routes.parse(urlsplit(target).query)
                    self.assertEqual(route, 'trakt_' + name + '_details')
                    actions = dict(item.actions)
                    if item.tag.values['type'] == 'episode':
                        linked = self.target(actions['Browse seasons (reads Trakt history)'])
                        self.assertEqual(routes.parse(urlsplit(linked).query),
                            ('trakt_feed_seasons', dict(feed=name, **detail)))
                    else:
                        self.assertNotIn('Browse seasons (reads Trakt history)', actions)
        self.assertEqual(self.events, [])

    def test_each_feed_reaches_own_show_filter_details_and_correct_return(self):
        names = {'continue': 'Open Continue watching', 'next': 'Open Next aired', 'calendar': 'Open personal calendar'}
        for name, return_label in names.items():
            with self.subTest(feed=name):
                target = self.season_target(name)
                _, scope = routes.parse(urlsplit(target).query)
                self.assertEqual(self.render(target, widget=True).state, 'ready')
                episodes, season, folder = self.rows[0]
                self.assertTrue(folder)
                show = 20 if name == 'next' else 31
                self.assertEqual(season.tag.values['ids'], ({'tvshow.trakt': str(show)}, 'tvshow.trakt'))
                self.assertEqual(routes.parse(urlsplit(episodes).query),
                                 ('trakt_feed_episodes', dict(scope, season=1)))
                self.assertEqual(self.render(episodes, widget=True).state, 'ready')
                self.assertEqual([item.tag.values['playcount'] for _, item, _ in self.rows], [1, 0, 0])
                actions = dict(self.rows[1][1].actions)
                filtered = self.target(actions['Aired unwatched episodes in this season'])
                self.assertEqual(routes.parse(urlsplit(filtered).query),
                                 ('trakt_feed_episodes', dict(scope, season=1, filter='aired_unwatched')))
                self.assertEqual(routes.parse(urlsplit(self.target(actions[return_label])).query),
                                 ('trakt_' + name, {'ref': scope['ref']}))
                self.assertNotIn('Open full list', actions)
                self.assertNotIn('Aired unwatched episodes — all regular seasons', actions)
                self.assertEqual(self.render(filtered, widget=True).state, 'ready')
                self.assertEqual(len(self.rows), 1)
                detail, episode, folder = self.rows[0]
                self.assertFalse(folder)
                self.assertEqual(episode.tag.values['ids'][0]['tvshow.trakt'], str(show))
                self.assertEqual(routes.parse(urlsplit(detail).query),
                                 ('trakt_feed_episode_details', dict(scope, season=1, episode=2)))
                self.assertEqual(self.render(detail).state, 'ready')
                self.assertIn('S1E2 — Episode 2', self.details[-1][0])
                if name == 'continue':
                    self.assertTrue(self.details[-1][0].startswith('Show title unavailable'))
                self.assertIn('No playable source or playback action', self.details[-1][1])

    def test_saved_season_distinguishes_same_named_episodes_after_series_rename(self):
        episode = self.episode
        self.episode = lambda show, number: dict(episode(show, number), title='Pilot')
        self.assertEqual(self.render(self.season_target('continue'), widget=True).state, 'ready')
        season = self.rows[0][0]
        self.assertEqual(self.render(season, widget=True).state, 'ready')
        labels = ['S1E1 — Pilot', 'S1E2 — Pilot', 'S1E3 — Pilot']
        self.assertEqual([item.label for _, item, _ in self.rows], labels)
        links = [link for link, _, _ in self.rows]

        def renamed(path):
            reply = self.response(path)
            if path.startswith('/sync/playback?'):
                reply.body[0]['show']['title'] = 'New [name]'
            return reply

        self.intercept = renamed
        self.library = self.reopen()
        self.assertEqual(self.render(season, widget=True).state, 'ready')
        self.assertEqual([link for link, _, _ in self.rows], links)
        self.assertEqual([item.label for _, item, _ in self.rows],
                         ['New (name) — ' + label for label in labels])
        self.assertEqual(self.render(links[1]).state, 'ready')
        self.assertEqual(self.details[-1][0], 'New (name) — S1E2 — Pilot')

    def test_strict_routes_prevent_invalid_feed_and_extra_scope_before_reads(self):
        scope = dict(feed='continue', ref='a' * 64, item='b' * 64)
        for route, args in [('trakt_feed_seasons', scope),
                            ('trakt_feed_episodes', dict(scope, season=10000, filter='aired_unwatched')),
                            ('trakt_feed_episode_details', dict(scope, season=10000, episode=10000))]:
            query = urlsplit(self.url(route, **args)).query
            self.assertLess(len(query), 512)
            self.assertEqual(routes.parse(query), (route, args))
            with self.assertRaises(ValueError):
                preview_routes.parse(query)
        base = urlsplit(self.url('trakt_feed_episodes', **scope, season=1)).query
        for query in (base.replace('feed=continue', 'feed=upcoming'), base + '&feed=next',
                      base.replace('season=1', 'season=0'), base.replace('season=1', 'season=01'),
                      base + '&mode=search', base + '&result=' + 'c' * 64,
                      base + '&episode=1', base + '&filter=unfinished', base + '&token=private'):
            with self.subTest(query=query):
                self.assertEqual(self.render('?' + query, widget=True).state, 'failed')
        self.assertEqual(self.calls, [])
        self.assertIn('trakt_feed_episode_details', routes.DETAIL_ROUTES)

    def test_saved_calendar_links_expire_at_airtime_even_if_provider_keeps_entry(self):
        seasons = self.season_target('calendar')
        self.assertEqual(self.render(seasons, widget=True).state, 'ready')
        episodes = self.rows[0][0]
        self.assertEqual(self.render(episodes, widget=True).state, 'ready')
        detail = self.rows[2][0]
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertIn('Episode 3', self.details[-1][0])
        self.details.clear()

        airtime = datetime(2026, 12, 1, tzinfo=timezone.utc)
        with patch.object(trakt_views, '_now', return_value=airtime):
            for target in (seasons, episodes, detail):
                with self.subTest(route=routes.parse(urlsplit(target).query)[0]):
                    self.library = self.reopen()
                    self.calls.clear()
                    directory = target != detail
                    self.assertEqual(self.render(target, widget=directory).state, 'unavailable')
                    self.assertEqual(self.rows, [])
                    self.assertEqual(self.ends, [(False, False)] if directory else [])
                    self.assertTrue(any('/calendars/my/shows/2026-12-01/' in path for path in self.calls))
                    self.assertFalse(any(path.startswith('/shows/') for path in self.calls))
        self.assertNotIn('Episode 3', repr(self.details))

    def test_successful_empty_filter_is_not_a_failed_directory(self):
        seasons = self.season_target('calendar')
        scope = routes.parse(urlsplit(seasons).query)[1]
        original = self.response
        def all_watched(path):
            if path.startswith('/shows/31/progress/watched?'):
                return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                    {'number': number, 'completed': True} for number in (1, 2, 3)]}]})
            return original(path)
        self.intercept = all_watched
        self.library = self.reopen()
        target = self.url('trakt_feed_episodes', **scope, season=1, filter='aired_unwatched')
        self.assertEqual(self.render(target, widget=True).state, 'empty')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(True, False)])
        self.assertEqual(self.events, [])

    def test_late_account_change_and_widget_detail_rejection_hide_rows(self):
        target = self.season_target('continue')
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual(self.render(self.rows[0][0], widget=True).state, 'ready')
        detail = self.rows[0][0]
        self.calls.clear()
        self.assertEqual(self.render(detail, widget=True).state, 'failed')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.details, [])
        self.on_close = self.store.disconnect
        self.assertEqual(self.render(detail).state, 'changed')
        self.assertNotIn('Episode 1', self.details[-1][1])
        self.assertEqual(self.ends, [])

    def test_cancel_offline_and_authorization_remain_distinct(self):
        target = self.season_target('calendar')
        original = self.response
        def offline(path):
            if path.startswith('/shows/'):
                raise ApiError('transport')
            return original(path)
        self.intercept = offline
        self.library = self.reopen()
        self.assertEqual(self.render(target, widget=True).state, 'offline')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.abort = True
        self.calls.clear()
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(self.calls, [])
        self.abort = False
        self.store.disconnect()
        self.assertEqual(self.render(target, widget=True).state, 'authorization_needed')
        self.assertEqual(self.events, [])


if __name__ == '__main__':
    unittest.main()
