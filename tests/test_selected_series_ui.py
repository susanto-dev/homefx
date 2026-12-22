"""Selected episode widget navigation using fabricated profile and series data."""
from datetime import datetime, timezone
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import routes as preview
from resources.lib import trakt_widget_routes as routes
from resources.lib.trakt_client import Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


class SelectedSeriesUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addon = 'plugin.video.homefx.development'
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self, addon_id=self.addon)
        self.intercept = self.reply
        self.count = 4

    def episode(self, number):
        return {'ids': {'trakt': 1000 + number}, 'season': 1, 'number': number,
                'title': 'Episode ' + str(number),
                'first_aired': '2099-01-01T00:00:00Z' if number == self.count else '2020-01-01T00:00:00Z'}

    def reply(self, path):
        if path.startswith('/sync/playback?'):
            return Response(200, body=[{'type': 'episode', 'progress': 35,
                'paused_at': '2022-01-01T00:00:00Z', 'show': {'ids': {'trakt': 20}},
                'episode': self.episode(3)}])
        if path == '/shows/20/seasons?extended=full':
            return Response(200, body=[{'number': 1, 'ids': {'trakt': 201}, 'episode_count': self.count}])
        if path == '/shows/20/seasons/1?extended=full':
            return Response(200, body=[self.episode(n) for n in range(1, self.count + 1)])
        if path.startswith('/shows/20/progress/watched?'):
            return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                {'number': n, 'completed': n == 1} for n in range(1, self.count + 1)]}]})
        return None

    def url(self, route, **params):
        return routes.url(route, addon_id=self.addon, **params)

    def choices(self):
        self.assertEqual(self.render(self.url('trakt_widget_menu'), widget=True).state, 'ready')
        target, item, folder = self.rows[7]
        self.assertEqual(item.label, 'Episodes across selected lists (reads Trakt history)')
        self.assertTrue(folder)
        self.assertEqual(target, self.url('trakt_selected_sources'))
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows],
                         ['Continue watching episodes', 'Next aired unwatched episode',
                          'Upcoming episodes', 'Aired unwatched episodes',
                          'Aired unwatched — last 7 days (rolling)', 'Aired unwatched — last 30 days (rolling)',
                          'Upcoming episodes — next 7 days (rolling)', 'Episodes airing today (UTC)'])
        choices = {}
        for target, item, folder in self.rows:
            route, scope = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_selected_episodes')
            self.assertTrue(folder)
            page = self.url('trakt_selected_page', **scope, page=1)
            self.assertEqual(item.actions, [('Open paged list', 'Container.Update(' + page + ')')])
            choices[scope['feed']] = target
        return choices

    def test_nonmodal_views_have_scoped_actions_and_distinct_episode_metadata(self):
        choices = self.choices()
        self.assertTrue(all(path == '/users/settings' for path in self.calls))
        expected = {'selected_continue': [3], 'next': [2], 'selected_upcoming': [4],
                    'selected_unwatched': [3, 2]}
        self.assertEqual(list(choices)[:4], list(expected))
        for feed in expected:
            target = choices[feed]
            with self.subTest(feed=feed):
                _, scope = routes.parse(urlsplit(target).query)
                self.assertEqual(self.render(target, widget=True).state, 'ready')
                self.assertEqual([item.tag.values['episode'] for _, item, _ in self.rows], expected[feed])
                for detail, item, folder in self.rows:
                    self.assertFalse(folder)
                    number = str(item.tag.values['episode'])
                    self.assertEqual(item.label, 'Synthetic show — S1E' + number + ' — Episode ' + number)
                    route, params = routes.parse(urlsplit(detail).query)
                    self.assertEqual(route, 'trakt_selected_details')
                    self.assertEqual(params, dict(scope, item=params['item']))
                    seasons = self.url('trakt_feed_seasons', **params)
                    page = self.url('trakt_selected_page', **scope, page=1)
                    self.assertEqual(item.actions, [
                        ('Browse seasons (reads Trakt history)', 'Container.Update(' + seasons + ')'),
                        ('Open paged list', 'Container.Update(' + page + ')')])
                self.assertEqual(self.render(detail, widget=True).state, 'failed')
                self.assertEqual(self.render(seasons, widget=True).state, 'ready')
                destination = self.url('trakt_next', ref=scope['ref']) if feed == 'next' else target
                self.assertEqual(self.rows[0][1].actions[-1][1], 'Container.Update(' + destination + ')')
        self.assertEqual(self.details, [])
        self.assertEqual(self.events, [])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_timed_widgets_reject_partial_reads_and_selection_changes_during_render(self, clock):
        choices = self.choices()
        original = self.episode
        self.episode = lambda n: dict(original(n), first_aired=(
            '2026-01-01T12:00:00Z' if n == 4 else '2026-01-01T00:00:00Z'))
        for feed, expected in [('selected_recent_7', [2, 3]), ('selected_recent_30', [2, 3]),
                               ('selected_upcoming_7', [4]), ('selected_today', [2, 3, 4])]:
            target = choices[feed]
            self.intercept = lambda path: Response(503) if '/progress/watched?' in path else self.reply(path)
            self.library = self.reopen()
            self.assertNotIn(self.render(target, widget=True).state, ('ready', 'empty'))
            self.assertEqual(self.rows, [])
            self.intercept = self.reply
            self.library = self.reopen()
            self.assertEqual(self.render(target, widget=True).state, 'ready')
            self.assertEqual([item.tag.values['episode'] for _, item, _ in self.rows], expected)
            self.assertTrue(all('UTC' in item.label for _, item, _ in self.rows))
            self.on_item = lambda: self.library.select_lists([])
            self.assertEqual(self.render(target, widget=True).state, 'changed')
            self.assertEqual(self.rows, [])
            self.assertEqual(self.ends, [(False, False)])
            self.on_item = lambda: None
            self.library.select_lists(['trakt-list:1'])
        self.assertEqual(self.events, [])

    def test_long_unwatched_view_pages_keep_detail_identity_after_restart(self):
        self.count = 123
        target = self.choices()['selected_unwatched']
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual(len(self.rows), 121)
        detail, item, _ = self.rows[-1]
        _, scope = routes.parse(urlsplit(target).query)
        def page(number):
            return self.url('trakt_selected_page', **scope, page=number)
        self.library = self.reopen()
        self.assertEqual(self.render(page(1), widget=True).state, 'ready')
        self.assertEqual(self.rows[-1][1].actions, [('Forward 5 pages', 'Container.Update(' + page(6) + ')'),
                                                   ('Last page', 'Container.Update(' + page(7) + ')')])
        self.assertEqual(self.render(page(7), widget=True).state, 'ready')
        self.assertIn('Page 7 of 7', self.categories[-1])
        self.assertEqual(self.rows[0][0], page(6))
        self.assertEqual(self.rows[-1][0], detail)
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertEqual(self.details[-1][0], item.label)
        self.library.select_lists([])
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.assertNotIn('Synthetic show', self.details[-1][1])

    def test_selection_change_and_over_limit_never_submit_rows(self):
        target = self.choices()['selected_continue']
        self.on_item = lambda: self.library.select_lists([])
        self.assertEqual(self.render(target, widget=True).state, 'changed')
        self.assertEqual(self.rows, [])
        self.on_item = lambda: None
        self.library.select_lists(['trakt-list:1'])
        self.items = [{'type': 'show', 'show': {'ids': {'trakt': i}, 'title': 'Show'}} for i in range(1, 12)]
        self.library = self.reopen()
        self.assertEqual(self.render(target, widget=True).state, 'selected_series_limit')
        self.assertIn('5 selected lists, 10 shows, 50 seasons and 5,000 episodes', self.categories[-1])
        self.assertIn('per-show folder', self.categories[-1])
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.assertEqual(self.events, [])

    def test_bad_feed_scope_and_public_routes_rejected_before_read(self):
        params = dict(feed='next', ref='a' * 64)
        for route, fields in [('trakt_selected_sources', {}), ('trakt_selected_episodes', params),
                              ('trakt_selected_page', dict(params, page=1)),
                              ('trakt_selected_details', dict(params, item='b' * 64))]:
            valid = self.url(route, **fields)
            with self.assertRaises(ValueError):
                preview.parse(urlsplit(valid).query)
            invalid = [valid + '&feed=next', valid + '&filter=all']
            if fields:
                invalid.extend([valid.replace('feed=next&', ''), valid.replace(params['ref'], '20')])
                invalid.extend(valid.replace('feed=next', 'feed=' + value)
                               for value in ('continue', 'calendar', 'selected_next', 'unknown'))
            for target in invalid:
                self.assertEqual(self.render(target, widget=True).state, 'failed')
        self.assertEqual(self.calls, [])
