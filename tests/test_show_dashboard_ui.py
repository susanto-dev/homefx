"""Selected show progress uses fabricated series and temporary account stores."""
import unittest
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import routes as preview
from resources.lib import trakt_widget_routes as routes
from resources.lib.trakt_client import Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


class ShowDashboardTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addon = 'plugin.video.homefx.development'
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self, addon_id=self.addon)
        self.intercept = self.reply
        self.completed = [True, False, False]

    def episode(self, n):
        return {'ids': {'trakt': 1000 + n}, 'season': 1, 'number': n, 'title': 'Episode ' + str(n),
                'first_aired': '2099-01-01T00:00:00Z' if n == 3 else '2020-01-01T00:00:00Z'}

    def reply(self, path):
        if path.startswith('/sync/playback?'):
            return Response(200, body=[{'type': 'episode', 'progress': 35,
                'paused_at': '2022-01-01T00:00:00Z', 'show': {'ids': {'trakt': 20}},
                'episode': self.episode(2)}] if self.completed == [True, False, False] else [])
        if path == '/shows/20/seasons?extended=full':
            return Response(200, body=[{'number': 1, 'ids': {'trakt': 201}, 'episode_count': 3}])
        if path == '/shows/20/seasons/1?extended=full':
            return Response(200, body=[self.episode(n) for n in (1, 2, 3)])
        if path.startswith('/shows/20/progress/watched?'):
            return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                {'number': n, 'completed': value} for n, value in enumerate(self.completed, 1)]}]})
        return None

    def url(self, route, **params):
        return routes.url(route, addon_id=self.addon, **params)

    def choices(self):
        self.assertEqual(self.render(self.url('trakt_widget_menu'), widget=True).state, 'ready')
        target, item, folder = self.rows[8]
        self.assertEqual(item.label, 'Show progress across selected lists (reads Trakt history)')
        self.assertTrue(folder)
        self.assertEqual(target, self.url('trakt_dashboard_sources'))
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows], ['All', 'In progress', 'Not started', 'Caught up', 'With upcoming episodes',
                          'With paused episodes', 'Unknown watch status', 'No known aired episodes'])
        self.assertTrue(all(folder and not item.actions for _, item, folder in self.rows))
        return [url for url, _, _ in self.rows]

    def test_picker_widget_summary_and_explicit_details(self):
        all_shows, started, new, current = self.choices()[:4]
        self.assertTrue(all(path == '/users/settings' for path in self.calls))
        for target in (all_shows, started):
            self.assertEqual(self.render(target, widget=True).state, 'ready')
            self.assertEqual(len(self.rows), 1)
            detail, item, folder = self.rows[0]
            self.assertFalse(folder)
            self.assertEqual(item.label, 'Synthetic show — 1/2 aired watched — Next S01E02')
            self.assertEqual(item.tag.values['type'], 'tvshow')
            self.assertEqual(item.tag.values['ids'][0], {'trakt': '20'})
            self.assertNotIn('playcount', item.tag.values)
            self.assertIn('Progress: In progress', item.tag.values['plot'])
            self.assertEqual(self.render(detail, widget=True).state, 'failed')
        for target in (new, current):
            self.assertEqual(self.render(target, widget=True).state, 'empty')
            self.assertEqual(self.rows, [])
            self.assertEqual(self.ends, [(True, False)])
        self.assertEqual(self.details, [])
        self.assertEqual(self.events, [])
        self.assertEqual(self.render(detail).state, 'ready')
        title, body = self.details[-1]
        self.assertEqual(title, 'Synthetic show')
        for part in ('Watched: 1/2 aired', 'Remaining: 1', 'Paused: 1', 'Upcoming: 1', 'Next S01E02',
                     'Regular seasons only', 'No playable source'):
            self.assertIn(part, body)

    def test_scoped_seasons_return_and_stale_started_link(self):
        _, started, _, current = self.choices()[:4]
        self.assertEqual(self.render(started, widget=True).state, 'ready')
        detail, item, _ = self.rows[0]
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_dashboard_details')
        self.assertEqual(params['feed'], 'dashboard_started')
        seasons = self.url('trakt_feed_seasons', **params)
        self.assertEqual(item.actions, [('Browse seasons (reads Trakt history)', 'Container.Update(' + seasons + ')')])
        self.assertEqual(self.render(seasons, widget=True).state, 'ready')
        episodes, season, _ = self.rows[0]
        back = ('Open show progress (In progress)', 'Container.Update(' + started + ')')
        self.assertIn(back, season.actions)
        self.assertEqual(self.render(episodes, widget=True).state, 'ready')
        self.assertIn(back, self.rows[0][1].actions)
        self.completed = [True, True, False]
        self.library = self.reopen()
        self.assertEqual(self.render(current, widget=True).state, 'ready')
        self.assertIn('Progress: Caught up', self.rows[0][1].tag.values['plot'])
        self.assertEqual(self.render(seasons, widget=True).state, 'unavailable')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.assertEqual(self.details[-1][0], 'HomeFX')

    def test_unknown_history_is_neither_new_nor_current(self):
        all_shows, _, new, current = self.choices()[:4]
        self.completed = []
        self.assertEqual(self.render(all_shows, widget=True).state, 'ready')
        item = self.rows[0][1]
        self.assertIn('Next unknown', item.label)
        self.assertIn('(2 unknown)', item.label)
        self.assertIn('Unknown watch status: 2', item.tag.values['plot'])
        for target in (new, current):
            self.assertEqual(self.render(target, widget=True).state, 'empty')
        self.completed = [False, False, False]
        self.library = self.reopen()
        self.assertEqual(self.render(new, widget=True).state, 'ready')
        self.assertIn('Next S01E01', self.rows[0][1].label)

    def test_incompatible_feed_domains_and_public_preview_rejected(self):
        ref, item = 'a' * 64, 'b' * 64
        for name, fields in [('trakt_dashboard_sources', {}), ('trakt_dashboard_shows', dict(ref=ref)),
                             ('trakt_dashboard_details', dict(ref=ref, item=item))]:
            valid = self.url(name, **fields, **({'feed': 'dashboard_all'} if fields else {}))
            with self.assertRaises(ValueError):
                preview.parse(urlsplit(valid).query)
            for query in (valid + '&page=1', valid + '&feed=next', valid.replace('dashboard_all', 'next')):
                if query != valid:
                    self.assertEqual(self.render(query, widget=True).state, 'failed')
        for route, extra in [('trakt_selected_episodes', {}), ('trakt_selected_page', {'page': 1}),
                             ('trakt_selected_details', {'item': item})]:
            with self.assertRaises(ValueError):
                self.url(route, feed='dashboard_started', ref=ref, **extra)
        self.assertEqual(self.calls, [])

    def test_unknown_watch_and_no_aired_views_distinguish_missing_data_and_failed_reads(self):
        unknown, no_aired = self.choices()[-2:]
        self.completed = []
        self.assertEqual(self.render(unknown, widget=True).state, 'ready')
        detail = self.rows[0][0]
        self.assertIn('(2 unknown)', self.rows[0][1].label)
        self.assertEqual(self.render(no_aired, widget=True).state, 'empty')
        original = self.episode
        self.episode = lambda n: dict(original(n), first_aired=None)
        self.library = self.reopen()
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.assertEqual(self.render(no_aired, widget=True).state, 'ready')
        self.assertIn('No known aired episodes', self.rows[0][1].label)
        self.intercept = lambda path: Response(503) if '/progress/watched?' in path else self.reply(path)
        for target in (unknown, no_aired):
            self.library = self.reopen()
            self.assertNotIn(self.render(target, widget=True).state, ('ready', 'empty'))
            self.assertEqual(self.rows, [])
            self.assertEqual(self.ends, [(False, False)])
