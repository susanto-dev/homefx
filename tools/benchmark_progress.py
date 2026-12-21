"""Count offline progress-widget reads and rendered rows across fresh sessions."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from widget_fixtures import WidgetDirectoryFixture
from resources.lib import trakt_views, trakt_widget_routes as routes
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


NOW = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)
LISTS = {1: range(1, 8), 2: range(4, 11)}
SELECTION = ['trakt-list:1', 'trakt-list:2']


def show(ident):
    return {'ids': {'trakt': ident}, 'title': f'Synthetic show {ident}'}


def episode(ident, number, stamp='2020-01-01T00:00:00Z'):
    return {'ids': {'trakt': 100 * ident + number}, 'season': 1, 'number': number,
            'title': f'Synthetic episode {number}', 'first_aired': stamp}


class Workload(WidgetDirectoryFixture, unittest.TestCase):
    """Use the same temporary stores, GET-only session and Kodi doubles as UI tests."""

    def setUp(self):
        super().setUp()
        self.intercept = self.responses
        self.fail_progress = False
        self.dashboard_history = False
        self.library = self.reopen()
        self.library.select_lists(SELECTION)
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self,
                                    addon_id='plugin.video.homefx.development')

    def responses(self, path):
        if path == '/users/settings' or path.startswith('/users/likes/lists?'):
            return None  # Fixture account and empty liked lists.
        if path.startswith('/users/me/lists?'):
            return Response(200, body=[{'ids': {'trakt': i}, 'name': f'List {i}'} for i in LISTS])
        for key, members in LISTS.items():
            if f'/lists/{key}/items?' in path:
                return Response(200, body=[{'type': 'show', 'show': show(i)} for i in members])
        if path.startswith('/sync/playback?'):
            return Response(200, body=[
                {'type': 'episode', 'progress': 35, 'paused_at': '2026-11-13T12:00:00Z',
                 'show': show(i), 'episode': episode(i, 2)} for i in range(1, 6)])
        if path == '/calendars/my/shows/2026-11-14/7?extended=full':
            stamp = '2026-11-16T10:00:00Z'
            return Response(200, body=[{'first_aired': stamp, 'show': show(i),
                                        'episode': episode(i, 13, stamp)} for i in range(1, 13)])
        if path.startswith('/shows/'):
            ident = int(path.split('/')[2])
            if path.endswith('/seasons?extended=full'):
                return Response(200, body=[{'number': 1, 'ids': {'trakt': ident + 500},
                                            'episode_count': 13}])
            if path.endswith('/seasons/1?extended=full'):
                aired = [episode(ident, n) for n in range(1, 13)]
                return Response(200, body=aired + [episode(ident, 13, '2026-11-16T10:00:00Z')])
            if path.endswith('/seasons/1/episodes/2?extended=full'):
                return Response(200, body=episode(ident, 2))
            if '/progress/watched?' in path:
                if self.fail_progress and ident == 10:
                    raise ApiError('transport')
                completed = 1
                if self.dashboard_history:
                    # Seven started, two caught up, one untouched.
                    completed = 1 if ident <= 7 else 12 if ident <= 9 else 0
                return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                    {'number': n, 'completed': n <= completed} for n in range(1, 13)]}]})
        raise AssertionError('Unexpected synthetic read')

    def sample(self, target, state, count, *, paged=False, expected=None):
        self.library = self.reopen()
        self.calls.clear()
        self.assertEqual(self.render(target, widget=not paged).state, state)
        self.assertEqual(self.ends, [(state == 'ready', False)])
        episodes = [item.tag.values for _, item, folder in self.rows if not folder]
        self.assertEqual(len(episodes), count)
        self.assertEqual(len(self.rows), count + int(paged))
        self.assertFalse(self.details)
        self.assertEqual([event[0] for event in self.events], ['loading', 'update', 'close'] if paged else [])
        self.events.clear()
        parents = [int(tag['ids'][0]['tvshow.trakt']) for tag in episodes]
        if expected is None:
            self.assertEqual(sorted(parents), list(range(1, count + 1)))
        else:
            self.assertEqual(list(zip(parents, [tag['episode'] for tag in episodes])), expected)
        return self.counts(len(episodes))

    def counts(self, rows):
        return {'gets': len(self.calls), 'rows': rows,
                'pause_reads': sum(path.startswith('/sync/playback?') for path in self.calls),
                'list_reads': sum('/items?' in path for path in self.calls),
                'history_reads': sum('/progress/watched?' in path for path in self.calls),
                'calendar_reads': sum(path.startswith('/calendars/') for path in self.calls)}

    def selected(self, report):
        self.library = self.reopen()
        self.assertEqual(self.render(routes.url('trakt_selected_sources'), widget=True).state, 'ready')
        feeds = {}
        for target, _, folder in self.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_selected_episodes')
            feeds[params['feed']] = target
        self.assertEqual(len(feeds), 4)
        paused = [(i, 2) for i in range(1, 6)]
        unwatched = paused + [(i, n) for i in range(1, 11) for n in range(2, 13) if (i, n) not in paused]
        for feed, expected in [('selected_continue', paused), ('next', [(i, 2) for i in range(1, 11)]),
                               ('selected_upcoming', [(i, 13) for i in range(1, 11)]),
                               ('selected_unwatched', unwatched)]:
            report['selected_next' if feed == 'next' else feed] = {
                phase: self.sample(feeds[feed], 'ready', len(expected), expected=expected)
                for phase in ('first', 'reopen')}
        target = urlsplit(feeds['selected_unwatched'])
        _, params = routes.parse(target.query)
        for name, page, expected in [('first_page', 1, unwatched[:20]), ('last_page', 6, unwatched[100:])]:
            link = routes.url('trakt_selected_page', addon_id=target.netloc, page=page, **params)
            report[name] = self.sample(link, 'ready', len(expected), paged=True, expected=expected)

    def dashboard(self, report):
        self.dashboard_history = True
        self.library = self.reopen()
        self.assertEqual(self.render(routes.url('trakt_dashboard_sources'), widget=True).state, 'ready')
        feeds = {}
        for target, _, folder in self.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_dashboard_shows')
            feeds[params['feed']] = target
        for feed, count in [('dashboard_all', 10), ('dashboard_started', 7)]:
            report[feed] = {}
            for phase in ('first', 'reopen'):
                self.library = self.reopen()
                self.calls.clear()
                self.assertEqual(self.render(feeds[feed], widget=True).state, 'ready')
                self.assertEqual(self.ends, [(True, False)])
                self.assertFalse(self.events or self.details)
                self.assertFalse(any(folder for _, _, folder in self.rows))
                shows = [int(item.tag.values['ids'][0]['trakt']) for _, item, _ in self.rows]
                self.assertEqual(sorted(shows), list(range(1, count + 1)))
                history = [int(path.split('/')[2]) for path in self.calls if '/progress/watched?' in path]
                self.assertEqual(sorted(history), list(range(1, 11)))
                report[feed][phase] = self.counts(len(shows))
        self.dashboard_history = False

    def exercise(self):
        report, targets = {}, {}
        for feed, count in [('continue', 5), ('calendar', 12), ('next', 10)]:
            self.library = self.reopen()
            self.assertEqual(self.render(routes.url(f'trakt_{feed}_sources'), widget=True).state, 'ready')
            [(target, _, folder)] = self.rows
            self.assertTrue(folder)
            targets[feed] = target
            report[feed] = {'first': self.sample(target, 'ready', count),
                            'reopen': self.sample(target, 'ready', count)}
        self.selected(report)
        self.dashboard(report)
        target = targets['next']
        self.fail_progress = True
        report['offline'] = self.sample(target, 'offline', 0)
        self.fail_progress = False
        report['retry'] = self.sample(target, 'ready', 10)

        def change_selection():
            self.on_item = lambda: None
            self.library.select_lists(SELECTION[:1])

        self.on_item = change_selection
        report['stale'] = self.sample(target, 'changed', 0)
        report['reselected'] = self.sample(target, 'ready', 7)
        return report


def measure():
    workload = Workload()
    try:
        with patch.object(trakt_views, '_now', return_value=NOW):
            workload.setUp()
            return workload.exercise()
    finally:
        workload.doCleanups()


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
