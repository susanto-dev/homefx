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
MIDNIGHT = datetime(2026, 11, 15, tzinfo=timezone.utc)
# Episode 1 is watched, 2–12 are unwatched and 13 has no progress entry.
# Exercise exact cutoffs at both opens, including one second beyond the far edge.
WINDOW_AIR_TIMES = (
    '2026-11-14T00:00:00Z', '2026-11-08T00:00:00Z', '2026-10-15T12:00:00Z',
    '2026-10-16T00:00:00Z', '2026-11-07T12:00:00Z', '2026-11-14T12:00:00Z',
    '2026-11-14T23:59:59Z', '2026-11-15T00:00:00Z', '2026-11-21T12:00:00Z',
    '2026-11-22T00:00:00Z', '2026-11-22T00:00:01Z', None, '2026-11-14T18:00:00Z',
)
LISTS = {1: range(1, 8), 2: range(4, 11)}
SELECTION = ['trakt-list:1', 'trakt-list:2']
CALENDAR = '/calendars/my/shows/2026-11-14/7?extended=full'
CALENDAR_LISTS = ['/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100',
                  '/users/me/lists/1/items?extended=full&page=1&limit=100',
                  '/users/me/lists/2/items?extended=full&page=1&limit=100']
MOVIE_HISTORY = '/users/me/watched/movies'
MOVIE_DETAILS = [f'/movies/{i}?extended=full' for i in (102, 103, 104)]
EPISODE_DETAILS = [f'/shows/{i}/seasons/1/episodes/2?extended=full' for i in range(1, 6)]
EPISODE_DETAILS.append('/shows/1/seasons/1/episodes/3?extended=full')
SHOW_HISTORY = [f'/shows/{i}/progress/watched?hidden=false&specials=false' for i in range(1, 6)]


def show(ident):
    return {'ids': {'trakt': ident}, 'title': f'Synthetic show {ident}'}


def episode(ident, number, stamp='2020-01-01T00:00:00Z'):
    return {'ids': {'trakt': 100 * ident + number}, 'season': 1, 'number': number,
            'title': f'Synthetic episode {number}', 'first_aired': stamp}


def account_pauses():
    # The movie and episode namespaces deliberately overlap. Duplicate pauses
    # and a newer completed pause should not trigger extra metadata reads.
    rows = []
    for i, (kind, ident, progress) in enumerate([
            ('movie', 102, 35), ('episode', 102, 35), ('movie', 103, 25), ('episode', 103, 55),
            ('episode', 202, 35), ('episode', 302, 40), ('episode', 402, 60), ('episode', 502, 70),
            ('movie', 104, 15), ('movie', 105, 100), ('movie', 105, 40), ('movie', 102, 10)]):
        row = {'type': kind, 'paused_at': f'2026-11-13T{23 - i:02}:00:00Z', 'progress': progress}
        if kind == 'movie':
            row['movie'] = {'ids': {'trakt': ident}}
        else:
            parent, number = divmod(ident, 100)
            row.update(show=show(parent), episode=episode(parent, number))
        rows.append(row)
    return rows[::-1]


class Workload(WidgetDirectoryFixture, unittest.TestCase):
    """Use the same temporary stores, GET-only session and Kodi doubles as UI tests."""

    def setUp(self):
        super().setUp()
        self.intercept = self.responses
        self.fail_progress = False
        self.calendar_lists = False
        self.mixed_pauses = False
        self.failed_read = None
        self.dashboard_history = False
        self.window_dates = False
        self.library = self.reopen()
        self.library.select_lists(SELECTION)
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self,
                                    addon_id='plugin.video.homefx.development')

    def responses(self, path):
        if path == self.failed_read:
            raise ApiError('transport')
        if path == MOVIE_HISTORY:
            return Response(200, body=[{'movie': {'ids': {'trakt': 104}}, 'plays': 1}])
        if path in MOVIE_DETAILS:
            ident = int(urlsplit(path).path.split('/')[2])
            return Response(200, body={'ids': {'trakt': ident}, 'title': f'Synthetic movie {ident}',
                                       'released': '2020-01-01'})
        if path == '/users/settings' or path.startswith('/users/likes/lists?'):
            return None  # Fixture account and empty liked lists.
        if path.startswith('/users/me/lists?'):
            return Response(200, body=[{'ids': {'trakt': i}, 'name': f'List {i}'} for i in LISTS])
        for key, members in LISTS.items():
            if f'/lists/{key}/items?' in path:
                rows = [{'type': 'show', 'show': show(i)} for i in members]
                if self.calendar_lists:
                    # Movie IDs collide with unselected calendar shows 11 and 12.
                    rows.append({'type': 'movie', 'movie': {'ids': {'trakt': 10 + key}, 'title': 'Synthetic movie'}})
                    if key == 1:
                        rows.append({'type': 'show', 'show': show(13)})  # Absent from the calendar.
                return Response(200, body=rows)
        if path.startswith('/sync/playback?'):
            if self.mixed_pauses:
                return Response(200, body=account_pauses())
            return Response(200, body=[
                {'type': 'episode', 'progress': 35, 'paused_at': '2026-11-13T12:00:00Z',
                 'show': show(i), 'episode': episode(i, 2)} for i in range(1, 6)])
        if path == CALENDAR:
            stamp = '2026-11-16T10:00:00Z'
            return Response(200, body=[{'first_aired': stamp, 'show': show(i),
                                        'episode': episode(i, 13, stamp)} for i in range(1, 13)])
        if path.startswith('/shows/'):
            ident = int(path.split('/')[2])
            if path.endswith('/seasons?extended=full'):
                return Response(200, body=[{'number': 1, 'ids': {'trakt': ident + 500},
                                            'episode_count': 13}])
            if path.endswith('/seasons/1?extended=full'):
                if self.window_dates:
                    return Response(200, body=[episode(ident, n, stamp)
                                               for n, stamp in enumerate(WINDOW_AIR_TIMES, 1)])
                aired = [episode(ident, n) for n in range(1, 13)]
                return Response(200, body=aired + [episode(ident, 13, '2026-11-16T10:00:00Z')])
            if path in EPISODE_DETAILS:
                number = int(urlsplit(path).path.split('/')[-1])
                return Response(200, body=episode(ident, number))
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

    def render(self, target, widget=False):
        prefs, session = self.library._preferences, self.library._session
        with patch.object(prefs, '_transaction', wraps=prefs._transaction) as transactions, \
                patch.object(session, 'assert_current', wraps=session.assert_current) as checks:
            result = super().render(target, widget)
            self.preference_transactions = transactions.call_count
            self.session_checks = checks.call_count
            return result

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
                'preference_transactions': self.preference_transactions,
                'session_checks': self.session_checks,
                'movie_history_reads': self.calls.count(MOVIE_HISTORY),
                'movie_detail_reads': sum(path.startswith('/movies/') for path in self.calls),
                'episode_detail_reads': sum('/episodes/' in path for path in self.calls),
                'pause_reads': sum(path.startswith('/sync/playback?') for path in self.calls),
                'list_reads': sum('/items?' in path for path in self.calls),
                'history_reads': sum('/progress/watched?' in path for path in self.calls),
                'calendar_reads': sum(path.startswith('/calendars/') for path in self.calls)}

    def continue_sample(self, target, feed, *, failure=None):
        self.library = self.reopen()
        self.calls.clear()
        self.failed_read = failure
        result = self.render(target, widget=True)
        self.failed_read = None
        expected = [('movie', 102), ('episode', 102), ('movie', 103), ('episode', 103),
                    ('episode', 202), ('episode', 302), ('episode', 402), ('episode', 502)]
        reads = ['/users/settings', '/sync/playback?page=1&limit=100']
        if feed != 'continue_episodes':
            reads += [MOVIE_HISTORY, *MOVIE_DETAILS]
        else:
            expected = [pair for pair in expected if pair[0] == 'episode']
        if feed != 'continue_movies':
            reads += SHOW_HISTORY + EPISODE_DETAILS
        else:
            expected = [pair for pair in expected if pair[0] == 'movie']
        failed = failure in reads
        self.assertEqual(result.state, 'offline' if failed else 'ready')
        self.assertEqual(self.ends, [(not failed, False)])
        self.assertFalse(self.events or self.details)
        if failed:
            self.assertEqual(self.rows, [])
            self.assertEqual(self.calls[-1], failure)
            self.assertEqual(len(self.calls), len(set(self.calls)))
            self.assertTrue(set(self.calls) <= set(reads))
        else:
            self.assertCountEqual(self.calls, reads)
            self.assertFalse(any(folder for _, _, folder in self.rows))
            tags = [item.tag.values for _, item, _ in self.rows]
            self.assertEqual([(tag['type'], int(tag['ids'][0]['trakt'])) for tag in tags], expected)
        return self.counts(len(self.rows))

    def account_continue(self, report):
        self.library = self.reopen()
        self.calls.clear()
        self.assertEqual(self.render(routes.url('trakt_continue_sources'), widget=True).state, 'ready')
        self.assertEqual(self.calls, ['/users/settings'])
        feeds = {}
        for target, _, folder in self.rows:
            route, params = routes.parse(urlsplit(target).query)
            self.assertTrue(folder)
            self.assertEqual(route, 'trakt_continue')
            feeds[params.get('feed', 'continue_mixed')] = target
        self.assertEqual(len(self.rows), 3)
        self.assertEqual(list(feeds), ['continue_mixed', 'continue_movies', 'continue_episodes'])
        mixed = feeds['continue_mixed']
        # Keep the original five-show baseline for the existing saved URL.
        report['continue'] = {phase: self.sample(mixed, 'ready', 5) for phase in ('first', 'reopen')}
        self.mixed_pauses = True
        for feed, target in feeds.items():
            report[feed] = {
                'first': self.continue_sample(target, feed),
                'reopen': self.continue_sample(target, feed),
                'movie_offline': self.continue_sample(target, feed, failure=MOVIE_DETAILS[1]),
                'episode_offline': self.continue_sample(target, feed, failure=EPISODE_DETAILS[0]),
                'retry': self.continue_sample(target, feed),
            }
        self.mixed_pauses = False

    def selected(self, report):
        self.library = self.reopen()
        self.assertEqual(self.render(routes.url('trakt_selected_sources'), widget=True).state, 'ready')
        feeds = {}
        for target, _, folder in self.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_selected_episodes')
            feeds[params['feed']] = target
        self.assertEqual(len(feeds), 8)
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
        self.windows(feeds, report)

    def windows(self, feeds, report):
        # Reopen the same URLs and unchanged schedule. Episode 13 qualifies only
        # while future. Midnight moves episode 8 from upcoming into aired and today.
        expected = {
            'selected_recent_7': ([6, 2], [8, 7, 6]),
            'selected_recent_30': ([6, 2, 5, 4], [8, 7, 6, 2, 5]),
            'selected_upcoming_7': ([13, 7, 8, 9], [9, 10]),
            'selected_today': ([6, 13, 7], [8]),
        }
        with patch.object(self, 'window_dates', True):
            for feed, (first, reopen) in expected.items():
                report[feed] = {}
                for phase, clock, numbers in [('first', NOW, first), ('reopen', MIDNIGHT, reopen)]:
                    episodes = [(i, n) for n in numbers for i in range(1, 11)]
                    with patch.object(trakt_views, '_now', return_value=clock):
                        report[feed][phase] = self.sample(feeds[feed], 'ready', len(episodes), expected=episodes)
                    ids = [int(item.tag.values['ids'][0]['trakt']) for _, item, _ in self.rows]
                    self.assertEqual(ids, [100 * i + n for i, n in episodes])
                    history = [int(path.split('/')[2]) for path in self.calls if '/progress/watched?' in path]
                    self.assertEqual(sorted(history), list(range(1, 11)))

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

    def calendars(self, report):
        self.library = self.reopen()
        self.calls.clear()
        self.assertEqual(self.render(routes.url('trakt_calendar_sources'), widget=True).state, 'ready')
        self.assertEqual(self.calls, ['/users/settings'])
        feeds = {}
        for target, _, folder in self.rows:
            route, params = routes.parse(urlsplit(target).query)
            self.assertTrue(folder)
            self.assertEqual(route, 'trakt_calendar')
            feeds[params.get('feed', 'calendar')] = target
        self.assertEqual(len(self.rows), 2)
        self.assertEqual(list(feeds), ['calendar', 'calendar_selected'])
        self.calendar_lists = True
        for feed, target in feeds.items():
            selected = feed == 'calendar_selected'
            reads = ['/users/settings'] + (CALENDAR_LISTS if selected else []) + [CALENDAR]
            episodes = [(i, 13) for i in range(1, 11 if selected else 13)]
            report[feed] = {}
            for phase, failure in [('first', None), ('reopen', None), ('list_offline', CALENDAR_LISTS[-1]),
                                   ('calendar_offline', CALENDAR), ('retry', None)]:
                self.failed_read = failure
                failed = failure in reads
                expected = [] if failed else episodes
                report[feed][phase] = self.sample(target, 'offline' if failed else 'ready',
                                                  len(expected), expected=expected)
                self.assertEqual(self.calls, reads[:reads.index(failure) + 1] if failed else reads)
        self.calendar_lists = False

    def exercise(self):
        report = {}
        self.account_continue(report)
        self.calendars(report)
        self.library = self.reopen()
        self.assertEqual(self.render(routes.url('trakt_next_sources'), widget=True).state, 'ready')
        [(target, _, folder)] = self.rows
        self.assertTrue(folder)
        report['next'] = {phase: self.sample(target, 'ready', 10) for phase in ('first', 'reopen')}
        self.selected(report)
        self.dashboard(report)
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
