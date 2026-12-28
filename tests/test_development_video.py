"""Real Development video adapter with fabricated grants and isolated profiles."""
from functools import lru_cache
import hashlib
import io
import ssl
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'addons/plugin.video.homefx'))
sys.path.insert(0, str(ROOT / 'tools'))
from resources.lib import service_runtime, trakt_widget_routes as routes
from test_trakt_journey_integration import FramedService, Screen
import build_development_test as builder
import development_download

spec = importlib.util.spec_from_file_location('resources.lib.development_video',
    ROOT / 'addons/plugin.video.homefx.development/resources/lib/development_video.py')
video = importlib.util.module_from_spec(spec)
spec.loader.exec_module(video)
CONFIG = {'schema': 1, 'environment': 'Development', 'client_id': 'synthetic-public',
          'redirect_uri': 'urn:homefx:synthetic'}
ENV = {'HOMEFX_TRAKT_ENVIRONMENT': 'Development', 'TRAKT_CLIENT_ID': CONFIG['client_id'],
       'TRAKT_REDIRECT_URI': CONFIG['redirect_uri']}
WIDGET_TOPICS = ('Set up a saved list row', 'Choose a folder and check history use',
                 'Check a row after restart', 'Fix a blank or stale row', 'Troubleshoot by symptom')
WIDGET_SYMPTOMS = ('Missing list or blank row', 'Slow row or service wait', 'Unexpected sign-in',
                   'Wrong titles or progress', 'Back loses focus')


class VideoScreen(Screen):
    def addDirectoryItem(self, handle, target, item, folder):
        self.rows.append((target, item, folder))
        return True


class PagedFramedService(FramedService):
    """Fabricated provider pagination, retaining real HTTP response parsing."""
    def __init__(self, test):
        super().__init__(test)
        self.list_rows = [{'type': 'movie', 'movie': {'ids': {'trakt': 1000 + index},
            'title': 'Paged synthetic ' + str(index).zfill(3), 'released': '2020-01-01'}}
            for index in range(101)]
        self.list_rows[20] = {'type': 'show', 'show': {'ids': {'trakt': 20}, 'title': 'Synthetic show'}}
        self.discovery_rows = [{'ids': {'trakt': 3100 - index},
            'title': 'Discovery synthetic ' + str(index).zfill(3)} for index in range(101)]
        self.fail_later_page = False

    def collection(self, path):
        path = urlsplit(path).path
        if path in ('/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items'):
            return self.list_rows
        if path in ('/search/movie', '/search/show', '/movies/1000/related'):
            kind = path.rsplit('/', 1)[-1]
            return ([{'type': kind, kind: row} for row in self.discovery_rows]
                    if path.startswith('/search/') else self.discovery_rows)
        return None

    def respond(self, host, method, path, body, headers):
        rows = self.collection(path)
        if rows is not None:
            self.test.assertEqual(method, 'GET')
            self.test.assertIsNone(body)
            self.test.assertEqual(headers['trakt-api-key'], 'synthetic-public')
            self.test.assertIn(headers['Authorization'][7:], self.tokens)
            fields = parse_qs(urlsplit(path).query)
            page, limit = int(fields['page'][0]), int(fields['limit'][0])
            self.test.assertEqual(limit, 100)
            if self.fail_later_page and page == 2:
                return 503, {}
            return 200, rows[(page - 1) * limit:page * limit]
        if path == '/users/me/watched/movies':
            return 200, []
        return super().respond(host, method, path, body, headers)

    def __call__(self, host, **kwargs):
        connection = super().__call__(host, **kwargs)
        request, memory = connection.request, self.sockets[-1]
        def paged_request(method, path, **options):
            result = request(method, path, **options)
            rows = self.collection(path)
            if rows is not None:
                page = int(parse_qs(urlsplit(path).query)['page'][0])
                count = max(1, (len(rows) + 99) // 100)
                headers = ('\r\nX-Pagination-Page: ' + str(page) +
                           '\r\nX-Pagination-Page-Count: ' + str(count)).encode('ascii')
                memory.wire = memory.wire.replace(b'\r\n\r\n', headers + b'\r\n\r\n', 1)
            return result
        connection.request = paged_request
        return connection


class DevelopmentVideoTests(unittest.TestCase):
    """Shared isolated client for scenario tests, journeys and offline benchmarks."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.install = self.root / 'install'
        (self.install / 'resources').mkdir(parents=True)
        (self.install / 'resources/development.json').write_text(json.dumps(CONFIG))
        self.profile = self.root / 'profiles' / video.ADDON_ID
        self.program = self.root / 'profiles/script.homefx.development'
        self.program.mkdir(parents=True)
        (self.program / 'sentinel').write_bytes(b'synthetic unrelated profile')
        self.service = FramedService(self)
        self.factories = []
        self.paths = []
        for name in ('socket.create_connection', 'socket.getaddrinfo'):
            guard = patch(name, side_effect=AssertionError('real network forbidden'))
            mocked = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(mocked.assert_not_called)

        # Only this guarded memory-socket fixture reuses a verified context.
        # Patch the transport's reference, leaving the system SSL module alone.
        local_ssl = SimpleNamespace(create_default_context=lru_cache(maxsize=1)(ssl.create_default_context))
        binding = patch.object(service_runtime.trakt_transport, 'ssl', local_ssl)
        binding.start()
        self.addCleanup(binding.stop)

    def invoke(self, query='', *, confirm=True, addon_id=video.ADDON_ID, probe=None, abort_on_consent=False, local_info=None,
               search_text='', search_answers=None, on_search_select=None, setup_screen=None, navigation=True,
               timing_clock=None, on_search_input=None):
        screen = VideoScreen(self.service)
        screen.confirm = confirm
        screen.folders = []
        if setup_screen:
            setup_screen(screen)
        answers = iter([-1] if search_answers is None else search_answers)
        def search_input(heading):
            screen.events.append(('input', heading))
            if on_search_input is not None:
                on_search_input(screen)
            return search_text
        def search_select(heading, labels, preselect=-1):
            screen.events.append(('search_select', heading, tuple(labels), preselect))
            if on_search_select is not None:
                on_search_select(screen)
            return next(answers)
        screen.input, screen.select = search_input, search_select
        original_confirm = screen.yesno
        def consent(title, message):
            answer = original_confirm(title, message)
            if abort_on_consent:
                screen.abort = True
            return answer
        screen.yesno = consent
        class Addon:
            def getAddonInfo(inner, key):
                return {'id': addon_id, 'path': str(self.install)}[key]
        def translate(path):
            self.paths.append(path)
            self.assertEqual(path, 'special://profile/addon_data/' + video.ADDON_ID + '/')
            return str(self.profile)
        def factory(profile, client_id, redirect_uri, *, cancelled):
            self.factories.append(profile)
            return service_runtime.build_trakt(profile, client_id, redirect_uri,
                cancelled=cancelled, clock=self.service.wall,
                monotonic=lambda: self.service.elapsed, connection_factory=self.service)
        result = video.run(['plugin://' + addon_id + '/', '1', query], Addon(), screen,
            lambda: screen, screen, screen, screen.item, translate, runtime_factory=factory,
            probe=probe or (lambda profile: 'Overall: passed'), clock=timing_clock or (lambda: self.service.elapsed),
            local_info=local_info, update_container=screen.folders.append if navigation else None)
        return result, screen

    def connect_and_choose_lists(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])

    def assert_no_account_access(self):
        self.assertEqual(self.paths, [])
        self.assertEqual(self.factories, [])
        self.assertEqual(self.service.requests, [])
        self.assertFalse(self.profile.exists())

    def assert_history_consent(self, actions):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        _, widgets = self.invoke('?route=trakt_widget_menu')
        for action, label in actions:
            with self.subTest(action=action):
                self.assertEqual([(url, item.label, folder) for url, item, folder in menu.rows if action in url],
                                 [('plugin://' + video.ADDON_ID + '/' + action, label, False)])
                self.assertFalse(any(action in url for url, _, _ in widgets.rows))
                for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
                    with self.subTest(answer=kwargs):
                        ok, screen = self.invoke(action, **kwargs)
                        self.assertFalse(ok)
                        [(event, _, prompt)] = screen.events
                        self.assertEqual(event, 'confirm')
                        for word in ('trakt', 'history', 'pauses', 'selected lists', 'many requests'):
                            self.assertIn(word, prompt.lower())
                        self.assertEqual(screen.ends, [(False, False)])
        self.assert_no_account_access()

    def catalogue_fixture(self):
        self.connect_and_choose_lists()
        # Same number in different media namespaces, with two copies of the show.
        movie = {'type': 'movie', 'movie': {'ids': {'trakt': 20}, 'title': 'Twin + Moon', 'year': 2001}}
        show = {'type': 'show', 'show': {'ids': {'trakt': 20}, 'title': 'Twin + Moon', 'year': 2002}}
        personal = [movie, show]
        liked = [show, {'type': 'movie', 'movie': {'ids': {'trakt': 31}, 'title': 'Another movie'}}]
        def respond(host, method, path):
            if path.startswith('/users/me/lists/1/items?'):
                return 200, personal
            if path.startswith('/users/synthetic-owner/lists/2/items?'):
                return 200, liked
            return None
        self.service.hook = respond
        return personal

    def assert_catalogue_reads(self, start):
        expected = {'/users/settings', '/users/me/lists', '/users/likes/lists',
                    '/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items'}
        for host, method, path, body in self.service.requests[start:]:
            self.assertEqual((host, method, body), ('api.trakt.tv', 'GET', None))
            self.assertIn(urlsplit(path).path, expected)
            fields = parse_qs(urlsplit(path).query, keep_blank_values=True)
            if urlsplit(path).path.endswith('/items'):
                self.assertEqual(fields.pop('extended'), ['full'])
            if fields:
                self.assertEqual(fields.pop('limit'), ['100'])
                self.assertIn(fields, [{'page': ['1']}, {'page': ['2']}])

    def assert_search_list_reads(self, start, source=None, pages=1):
        self.assert_catalogue_reads(start)
        expected = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
        if source is not None:
            expected.extend(f'/users/{source}/items?extended=full&page={page}&limit=100'
                            for page in range(1, pages + 1))
        self.assertEqual([req[2] for req in self.service.requests[start:]], expected)

    def interrupted_list_index(self, cancel):
        def interrupt(screen):
            def index(host, method, path):
                if path.startswith('/users/likes/lists?'):
                    if cancel:
                        self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
                    else:
                        return 503, {'error': 'private upstream failure'}
            self.service.hook = index
        return interrupt

    def local_widget_help(self, *, symptom_menus=(), **kwargs):
        (self.install / 'resources/development.json').unlink(missing_ok=True)
        with patch.object(video.development_config, 'load_config') as load:
            success, root = self.invoke()
            self.assertTrue(success)
            (url, folder), = [(url, folder) for url, item, folder in root.rows if item.label == 'Widget setup help']
            self.assertEqual((url, folder), ('plugin://' + video.ADDON_ID + '/?action=widget_help', False))
            result, screen = self.invoke('?' + urlsplit(url).query, **kwargs)
            load.assert_not_called()
        self.assertFalse(self.profile.exists())
        self.assertFalse(self.paths or self.factories or self.service.requests)
        self.assertFalse(screen.rows or screen.folders)
        self.assertEqual(screen.ends, [(False, False)])
        for index, event in enumerate(screen.events):
            if index in symptom_menus:
                self.assertEqual(event[:3], ('search_select', 'Widget setup — Troubleshoot by symptom',
                                            WIDGET_SYMPTOMS))
            else:
                self.assertEqual(event[:3], ('search_select', 'HomeFX Development Video — Widget setup', WIDGET_TOPICS))
        return result, screen

    def assert_wait(self, expected, now=1000):
        before = len(self.factories), len(self.service.requests)
        with patch.object(video.time, 'time', return_value=now):
            success, screen = self.invoke('?action=status')
        self.assertTrue(success)
        self.assertEqual(before, (len(self.factories), len(self.service.requests)))
        [(_, message)] = screen.details
        self.assertIn(f'Local Trakt wait: {expected}.', message)
        self.assertNotIn(str(self.root), message)
        self.assertNotRegex(message.lower(), r'synthetic|private|sqlite|realdebrid|https?://')
        if expected != 'none active':
            self.assertNotIn('check the original folder once', message)

    def next_fixture(self, second_show_episodes=1):
        self.assertTrue(self.invoke('?action=connect')[0])
        original = self.service.respond
        state = {'failed': False, 'remove': False, 'paused': False}
        shows = [{'type': 'show', 'show': {'ids': {'trakt': ident},
                  'title': 'Synthetic show ' + str(ident)}} for ident in (20, 30)]
        def respond(host, method, path, body, headers):
            if '/items?' in path:
                rows = shows[:1] if '/me/' in path else shows
                return 200, [row for row in rows if not state['remove'] or row['show']['ids']['trakt'] != 20]
            if path.startswith('/sync/playback?'):
                return 200, ([{'type': 'episode', 'progress': 25,
                    'paused_at': '2026-11-13T00:00:00Z',
                    'episode': {'ids': {'trakt': 202}, 'season': 1, 'number': 2},
                    'show': shows[0]['show']}] if state['paused'] else [])
            for ident in (20, 30):
                prefix = '/shows/' + str(ident)
                count = 3 if ident == 20 else second_show_episodes
                if path == prefix + '/seasons?extended=full':
                    return 200, [{'number': 1, 'ids': {'trakt': ident * 10}, 'episode_count': count}]
                if path == prefix + '/seasons/1?extended=full':
                    return 200, [{'season': 1, 'number': number,
                        'ids': {'trakt': ident * 10 + number},
                        'title': 'Synthetic episode ' + str(ident * 10 + number),
                        'first_aired': ('2099' if number == 3 else '2020' if ident == 20 else '2021')
                                       + '-01-01T00:00:00Z'} for number in range(1, count + 1)]
                if path == prefix + '/progress/watched?hidden=false&specials=false':
                    if state['failed'] and ident == 30:
                        return 403, {}
                    return 200, {'seasons': [{'number': 1, 'episodes': [
                        {'number': number, 'completed': ident == 20 and number == 1}
                        for number in range(1, count + 1)]}]}
            return original(host, method, path, body, headers)
        self.service.respond = respond
        self.assertTrue(self.invoke('?action=choose')[0])
        return state

    def dashboard_views(self):
        before = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(url for url, item, folder in menu.rows
                      if folder and item.label == 'Show progress across selected lists (reads Trakt history)')
        self.assertEqual(routes.parse(urlsplit(source).query), ('trakt_dashboard_sources', {}))
        success, choices = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        self.assertEqual([item.label for _, item, _ in choices.rows],
                         ['All', 'In progress', 'Not started', 'Caught up', 'With upcoming episodes',
                          'With paused episodes', 'Unknown watch status', 'No known aired episodes'])
        views = {}
        for target, _, folder in choices.rows:
            self.assertTrue(folder)
            self.assertEqual(urlsplit(target).netloc, video.ADDON_ID)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_dashboard_shows')
            self.assertEqual(set(params), {'feed', 'ref'})
            self.assertRegex(params['ref'], r'^[a-f0-9]{64}$')
            views[params['feed']] = target
        self.assertEqual(list(views), ['dashboard_all', 'dashboard_started', 'dashboard_new', 'dashboard_current', 'dashboard_upcoming', 'dashboard_paused',
                          'dashboard_unknown_watch', 'dashboard_no_aired'])
        self.assertTrue(all(req[2] == '/users/settings' for req in self.service.requests[before:]))
        return views

    def selected_episode_views(self):
        before = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(url for url, item, folder in menu.rows
                      if folder and item.label == 'Episodes across selected lists (reads Trakt history)')
        self.assertEqual(routes.parse(urlsplit(source).query), ('trakt_selected_sources', {}))
        success, choices = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        self.assertEqual([item.label for _, item, _ in choices.rows],
                         ['Continue watching episodes', 'Next aired unwatched episode',
                          'Upcoming episodes', 'Aired unwatched episodes',
                          'Aired unwatched — last 7 days (rolling)', 'Aired unwatched — last 30 days (rolling)',
                          'Upcoming episodes — next 7 days (rolling)', 'Episodes airing today (UTC)'])
        views = {}
        for target, item, folder in choices.rows:
            self.assertTrue(folder)
            self.assertEqual(urlsplit(target).netloc, video.ADDON_ID)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_selected_episodes')
            self.assertEqual(set(params), {'feed', 'ref'})
            self.assertRegex(params['ref'], r'^[a-f0-9]{64}$')
            command = dict(item.actions)['Open paged list']
            page = command[len('Container.Update('):-1]
            self.assertEqual(urlsplit(page).netloc, video.ADDON_ID)
            self.assertEqual(routes.parse(urlsplit(page).query), ('trakt_selected_page', dict(params, page=1)))
            views[params['feed']] = (target, page)
        self.assertEqual(list(views), ['selected_continue', 'next', 'selected_upcoming', 'selected_unwatched',
                         'selected_recent_7', 'selected_recent_30', 'selected_upcoming_7', 'selected_today'])
        self.assertTrue(all(req[2] == '/users/settings' for req in self.service.requests[before:]))
        return views

    def discovery_fixture(self):
        self.invoke('?action=connect')
        original = self.service.respond
        state = {'result': 'content'}
        results = [{'ids': {'trakt': 32}, 'title': 'Zulu synthetic result', 'year': 2020},
                   {'ids': {'trakt': 31}, 'title': 'Alpha synthetic result', 'year': None}]
        def respond(host, method, path, body, headers):
            parsed = urlsplit(path)
            if parsed.path in ('/search/movie', '/search/show', '/movies/10/related'):
                fields = parse_qs(parsed.query)
                self.assertEqual(fields.get('page'), ['1'])
                self.assertEqual(fields.get('limit'), ['100'])
                self.assertNotIn('personalized', fields)
                if parsed.path.startswith('/search/'):
                    kind = parsed.path.rsplit('/', 1)[-1]
                    self.assertEqual(fields.get('fields'), ['title'])
                    self.assertEqual(fields.get('query'),
                        [r'Synthetic \+ movie' if kind == 'movie' else 'Synthetic show'])
                    payload = [{'type': kind, 'score': 1, kind: row} for row in results]
                else:
                    self.assertEqual(set(fields), {'page', 'limit'})
                    payload = results
                if state['result'] == 'failed':
                    return 403, {}
                return 200, payload if state['result'] == 'content' else []
            status, payload = original(host, method, path, body, headers)
            if '/items?' in path:
                payload[0]['movie']['title'] = 'Synthetic + movie'
            return status, payload
        self.service.respond = respond
        self.assertTrue(self.invoke('?action=choose')[0])
        success, sources = self.invoke('?route=trakt_sources')
        self.assertTrue(success)
        success, listing = self.invoke('?' + urlsplit(sources.rows[0][0]).query)
        self.assertTrue(success)
        return state, listing

    def discovery_action(self, listing, kind, label):
        item = next(item for _, item, _ in listing.rows
                    if item.tag.values['type'] == ('tvshow' if kind == 'show' else kind))
        command = next(command for name, command in item.actions if name == label)
        self.assertTrue(command.startswith('Container.Update(') and command.endswith(')'))
        target = command[len('Container.Update('):-1]
        self.assertEqual(urlsplit(target).netloc, video.ADDON_ID)
        self.assertNotIn('Synthetic', target)
        self.assertNotIn('query=', target)
        return target

    def discovery_series_fixture(self):
        state, listing = self.discovery_fixture()
        state.update(seasons=[1, 2], remove_episode=False, corrupt=False)
        original = self.service.respond
        def episode(number, season=1):
            return {'season': season, 'number': number, 'ids': {'trakt': 300 + season * 10 + number},
                    'title': 'Discovered episode ' + str(number),
                    'first_aired': '2999-01-01T00:00:00Z' if number == 3 else '2020-01-01T00:00:00Z'}
        def rows(season):
            result = [episode(number, season) for number in ([1, 2, 3] if season == 1 else [1])
                      if not (state['remove_episode'] and season == 1 and number == 2)]
            if state['corrupt'] and season == 1:
                result[0]['ids'] = result[1]['ids']
            return result
        def respond(host, method, path, body, headers):
            if path == '/shows/31/seasons?extended=full':
                return 200, [{'number': season, 'ids': {'trakt': 31000 + season},
                              'episode_count': len(rows(season))} for season in state['seasons']]
            for season in (1, 2):
                if path == '/shows/31/seasons/' + str(season) + '?extended=full':
                    return 200, rows(season)
            if path == '/shows/31/progress/watched?hidden=false&specials=false':
                return 200, {'seasons': [{'number': season, 'episodes': [
                    {'number': item['number'], 'completed': season == 1 and item['number'] == 1}
                    for item in rows(season)]} for season in state['seasons']]}
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'episode', 'show': {'ids': {'trakt': 31}},
                    'episode': episode(2), 'progress': 25, 'paused_at': '2020-01-02T00:00:00Z'}]
            return original(host, method, path, body, headers)
        self.service.respond = respond
        search = self.discovery_action(listing, 'show', 'Search this title (Trakt)')
        success, results = self.invoke('?' + urlsplit(search).query)
        self.assertTrue(success)
        selected = next(row for row in results.rows if row[1].tag.values['ids'][0]['trakt'] == '31')
        self.assertFalse(selected[2])
        self.assertEqual(routes.parse(urlsplit(selected[0]).query)[0], 'trakt_discovery_details')
        command = next(command for label, command in selected[1].actions
                       if label == 'Browse seasons (reads Trakt history)')
        seasons = command[len('Container.Update('):-1]
        self.assertEqual(routes.parse(urlsplit(seasons).query)[0], 'trakt_discovery_seasons')
        return state, seasons, selected[0]

    def paged_fixture(self):
        self.service = PagedFramedService(self)
        self.connect_and_choose_lists()
        success, root = self.invoke()
        self.assertTrue(success)
        source = next(target for target, item, _ in root.rows
                      if item.label == 'Browse selected lists (20 per page)')
        self.assertEqual(routes.parse(urlsplit(source).query), ('trakt_browse_sources', {}))
        success, lists = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        return lists.rows[0][0]

    @staticmethod
    def paged_titles(screen):
        return [row for row in screen.rows if routes.parse(urlsplit(row[0]).query)[0]
                not in {'trakt_list_page', 'trakt_discovery_page'}]


class EntryTests(DevelopmentVideoTests):
    """Menu routes, local configuration and the isolated installable ZIP."""

    def test_root_shutdown_before_loading_during_staging_or_after_last_row(self):
        def setup(screen):
            if stage == 'start':
                screen.abort = True
            elif stage == 'item':
                screen.on_item = lambda: setattr(screen, 'abort', True)
            else:
                submit = screen.addDirectoryItem

                def interrupt(handle, target, item, folder):
                    screen.abort = target.endswith('?action=time_list')
                    return submit(handle, target, item, folder)
                screen.addDirectoryItem = interrupt

        for stage, count in (('start', 0), ('item', 0), ('last', 25)):
            with self.subTest(stage=stage):
                ok, screen = self.invoke(setup_screen=setup)
                self.assertFalse(ok)
                self.assertEqual(len(screen.rows), count)
                self.assertEqual(screen.ends, [(False, False)])
        self.assert_no_account_access()

    def test_root_rejected_search_row_still_closes_the_directory(self):
        def setup(screen):
            submit = screen.addDirectoryItem

            def reject_search(handle, target, item, folder):
                if target.endswith('?action=search_movies'):
                    return False
                return submit(handle, target, item, folder)
            screen.addDirectoryItem = reject_search

        ok, screen = self.invoke(setup_screen=setup)
        self.assertFalse(ok)
        self.assertEqual(screen.ends, [(False, False)])
        self.assert_no_account_access()

    def test_directory_completion_raising_after_delivery_is_never_retried(self):
        def setup(screen):
            finish = screen.endOfDirectory

            def interrupted(*args, **kwargs):
                finish(*args, **kwargs)
                raise RuntimeError('synthetic')
            screen.endOfDirectory = interrupted

        for query, succeeded in (('', True), ('?action=device_info', False)):
            with self.subTest(query=query):
                ok, screen = self.invoke(query, setup_screen=setup)
                self.assertFalse(ok)
                self.assertEqual(screen.ends, [(succeeded, False)])
        self.assert_no_account_access()

    def test_shutdown_before_detail_preserves_parent_but_directories_still_finish(self):
        detail = '?route=trakt_details&ref=' + 'a' * 64 + '&item=' + 'b' * 64
        for query, expected in ((detail, []), ('?route=trakt_sources', [(False, False)]),
                                (detail + '&private=1', [(False, False)])):
            with self.subTest(query=query):
                ok, screen = self.invoke(query, setup_screen=lambda ui: setattr(ui, 'abort', True))
                self.assertFalse(ok)
                self.assertEqual(screen.ends, expected)
                self.assertFalse(screen.rows or screen.details)
        self.assert_no_account_access()

    def test_shutdown_during_local_diagnostics_suppresses_the_report(self):
        def remember(ui):
            nonlocal screen
            screen = ui

        def interrupt(*args):
            screen.abort = True
            return 'Overall: failed'

        for action in ('device_info', 'probe', 'connect'):
            with self.subTest(action=action):
                screen = None
                ok, _ = self.invoke('?action=' + action, setup_screen=remember,
                                    local_info=interrupt, probe=interrupt)
                self.assertFalse(ok)
                self.assertEqual(screen.details, [])
                self.assertEqual(screen.ends, [(False, False)])
        self.assertFalse(self.factories or self.service.requests)

    def test_shutdown_at_consent_skips_result_popup_and_closes_once(self):
        for action in ('connect', 'disconnect', 'choose'):
            with self.subTest(action=action):
                ok, screen = self.invoke('?action=' + action, abort_on_consent=True)
                self.assertFalse(ok)
                self.assertEqual(screen.details, [])
                self.assertEqual(screen.ends, [(False, False)])
        self.assert_no_account_access()

    def test_shutdown_while_opening_progress_skips_updates_and_account_access(self):
        def shutdown(screen):
            screen.create = lambda *args: setattr(screen, 'abort', True)

        for action in ('check_lists', 'compare_movies', 'find_list', 'find_continue', 'search_list', 'time_list'):
            with self.subTest(action=action):
                ok, screen = self.invoke('?action=' + action, search_text='demo', search_answers=[0],
                                         setup_screen=shutdown)
                self.assertTrue(screen.abort)
                self.assertFalse(ok)
                self.assertEqual(screen.events.count(('close',)), 1)
                self.assertNotIn(('update', 0), screen.events)
                self.assertEqual(screen.details, [])
        self.assert_no_account_access()

    def test_shutdown_when_failed_search_closes_progress_does_not_open_error_dialog(self):
        def setup(screen):
            screen.on_close = lambda: setattr(screen, 'abort', True)

        ok, screen = self.invoke('?action=search_movies', search_text='Movie', setup_screen=setup)
        self.assertFalse(ok)
        self.assertIn(('close',), screen.events)
        self.assertEqual(screen.details, [])
        self.assertEqual(screen.ends, [])
        self.assertEqual(self.service.requests, [])

    def test_root_invalid_and_declined_actions_have_no_storage_or_network(self):
        result, screen = self.invoke()
        self.assertTrue(result)
        self.assertEqual(len(screen.rows), 25)
        for query in ('?action=connect', '?action=choose', '?action=status', '?action=probe'):
            self.invoke(query, confirm=False)
        for query in ('?action=connect&action=choose', '?action=write', '?route=trakt_sources&private=1',
                      '?action=widget_help&topic=synthetic-private',
                      '?action=search_catalogue&query=synthetic-private',
                      '?action=search_list&query=synthetic-private',
                      '?action=find_list&query=synthetic-private',
                      '?action=check_lists&ref=synthetic-private',
                      '?action=calendar_days&feed=calendar_selected',
                      '?action=compare_shows&feed=dashboard_all',
                      '?action=compare_movies&filter=watched',
                      '?action=unwatched_by_show&feed=next',
                      '?action=find_continue&feed=continue_movies', '?action=find_continue&query=synthetic-private',
                      '?action=search_movies&query=synthetic-private', '?action=search_shows&route=trakt_sources'):
            self.assertFalse(self.invoke(query)[0])
        self.assertFalse(self.invoke('?action=connect', addon_id='plugin.video.homefx')[0])
        self.assert_no_account_access()

    def test_failed_storage_and_invalid_public_config_never_connect(self):
        _, screen = self.invoke('?action=connect', probe=lambda profile: 'Overall: not passed')
        self.assertTrue(any('Overall: not passed' in body for _, body in screen.details))
        self.assertEqual(self.factories, [])
        (self.install / 'resources/development.json').write_text(json.dumps(dict(CONFIG, environment='Production')))
        self.invoke('?action=connect')
        self.assertEqual(self.factories, [])
        self.assertEqual(self.service.requests, [])

    def test_packaged_native_menu_and_explicit_build_check_without_profile_or_network(self):
        archive = builder.build(self.root / 'native-package', ENV, video=True)
        with ZipFile(archive) as zipped:
            zipped.extractall(self.root / 'native')
        installed = self.root / 'native' / video.ADDON_ID
        child = r"""
import socket, sys, types
from pathlib import Path
root = Path(sys.argv[1])
ident = 'plugin.video.homefx.development'
rows, ends = [], []
opens, messages = [], []
def audit(event, args):
    if event == 'open' and isinstance(args[0], str):
        opens.append(Path(args[0]).name)
sys.addaudithook(audit)
def forbidden(*args, **kwargs): raise AssertionError('unexpected side effect')
socket.create_connection = socket.getaddrinfo = forbidden
class Addon:
    def getAddonInfo(self, key):
        assert key == 'id'
        return ident
class Item:
    def __init__(self, label): self.label = label
class Plugin:
    def setPluginCategory(self, handle, category): assert handle == 1
    def addDirectoryItem(self, handle, target, item, folder):
        rows.append((target, folder))
        return True
    def endOfDirectory(self, handle, succeeded, cacheToDisc):
        ends.append((succeeded, cacheToDisc))
sys.modules['xbmc'] = types.SimpleNamespace(Monitor=lambda: types.SimpleNamespace(abortRequested=lambda: False))
sys.modules['xbmcaddon'] = types.SimpleNamespace(Addon=Addon)
sys.modules['xbmcgui'] = types.SimpleNamespace(Dialog=lambda: object(), DialogProgress=forbidden, ListItem=Item)
sys.modules['xbmcplugin'] = Plugin()
sys.modules['xbmcvfs'] = types.SimpleNamespace(translatePath=forbidden)
sys.path.insert(0, str(root))
sys.argv = ['plugin://' + ident + '/', '1', '']
exec(compile((root / 'default.py').read_bytes(), str(root / 'default.py'), 'exec'), {'__name__': '__main__'})
assert len(rows) == 25 and ends == [(True, False)]
assert ('plugin://' + ident + '/?action=unwatched_by_show', False) in rows
assert ('plugin://' + ident + '/?action=compare_movies', False) in rows
assert ('plugin://' + ident + '/?action=compare_shows', False) in rows
assert ('plugin://' + ident + '/?action=find_continue', False) in rows
assert ('plugin://' + ident + '/?action=calendar_days', False) in rows
assert rows[-1] == ('plugin://' + ident + '/?action=time_list', False)
assert ('plugin://' + ident + '/?action=search_list', False) in rows
assert ('plugin://' + ident + '/?action=find_list', False) in rows
assert ('plugin://' + ident + '/?action=check_lists', False) in rows
assert all(url.startswith('plugin://' + ident + '/?') for url, _ in rows)
assert {url for url, folder in rows if folder} == {
    'plugin://' + ident + '/?route=trakt_sources',
    'plugin://' + ident + '/?route=trakt_movie_sources',
    'plugin://' + ident + '/?route=trakt_browse_sources',
    'plugin://' + ident + '/?route=trakt_catalogue_sources',
    'plugin://' + ident + '/?route=trakt_widget_menu'}
assert 'build.json' not in opens and 'fanart.png' not in opens

# Invoke the packaged action through Kodi's entry point with no working app configuration.
class Installed(Addon):
    def getAddonInfo(self, key):
        return str(root) if key == 'path' else super().getAddonInfo(key)
sys.modules['xbmcaddon'].Addon = Installed
sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(textviewer=lambda title, text: messages.append(text))
(root / 'resources/development.json').write_text('DO-NOT-REPORT')
(root / 'resources/private.txt').write_text('DO-NOT-REPORT')
entry = compile((root / 'default.py').read_bytes(), str(root / 'default.py'), 'exec')
prompts = []
dialog = sys.modules['xbmcgui'].Dialog
sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(input=lambda heading: prompts.append(heading) or '')
sys.argv[2] = '?action=find_list'
opens.clear()
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 1 and 'development.json' not in opens and ends == [(True, False)]
sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(yesno=lambda title, text: prompts.append(text) or False)
sys.argv[2] = '?action=check_lists'
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 2 and 'development.json' not in opens and ends == [(True, False), (False, False)]
sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(
    select=lambda heading, choices, **kwargs: prompts.append(heading) or -1)
sys.argv[2] = '?action=calendar_days'
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 3 and 'Trakt' in prompts[-1] and 'development.json' not in opens
sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(
    select=lambda heading, choices, **kwargs: prompts.append(heading) or 2,
    input=lambda heading: prompts.append(heading) or '')
sys.argv[2] = '?action=find_continue'
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 5 and 'Trakt history' in prompts[-2] and 'local' in prompts[-1]
assert 'development.json' not in opens
assert ends == [(True, False), (False, False), (False, False)]
sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(yesno=lambda title, text: prompts.append(text) or False)
sys.argv[2] = '?action=compare_shows'
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 6 and 'history' in prompts[-1] and 'development.json' not in opens
assert ends == [(True, False)] + [(False, False)] * 3
sys.argv[2] = '?action=compare_movies'
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 7 and 'history' in prompts[-1] and 'development.json' not in opens
assert ends == [(True, False)] + [(False, False)] * 4
sys.argv[2] = '?action=unwatched_by_show'
exec(entry, {'__name__': '__main__'})
assert len(prompts) == 8 and 'history' in prompts[-1] and 'development.json' not in opens
assert ends == [(True, False)] + [(False, False)] * 5
sys.modules['xbmcgui'].Dialog = dialog
sys.argv[2] = '?action=device_info'
opens.clear()
exec(entry, {'__name__': '__main__'})
assert ends[-1] == (False, False)
assert 'Installed runtime files: match' in messages.pop().splitlines()
assert 'build.json' in opens and 'fanart.png' in opens
assert 'development.json' not in opens and 'private.txt' not in opens

def deny_artwork(event, args):
    if event == 'open' and isinstance(args[0], str) and Path(args[0]).name == 'fanart.png':
        raise PermissionError('DO-NOT-REPORT')
sys.addaudithook(deny_artwork)
exec(entry, {'__name__': '__main__'})
report = messages.pop()
assert 'Installed runtime files: unavailable' in report.splitlines()
assert 'DO-NOT-REPORT' not in report and str(root) not in report
"""
        result = subprocess.run([sys.executable, '-c', child, str(installed)],
                                capture_output=True, timeout=15, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout, b'')
        self.assertFalse(self.profile.exists())

    def test_rehashed_video_config_and_entry_tampering_are_rejected(self):
        archive = builder.build(self.root / 'tamper-package', ENV, video=True)
        for filename, replacement in (
                ('resources/development.json', json.dumps(dict(CONFIG, environment='Production')).encode()),
                ('resources/development.json', json.dumps(dict(CONFIG, client_secret='synthetic-forbidden')).encode()),
                ('default.py', b'raise RuntimeError("unreviewed entry")')):
            output = io.BytesIO()
            with ZipFile(archive) as source, ZipFile(output, 'w', compression=ZIP_DEFLATED) as target:
                for entry in source.infolist():
                    value = replacement if entry.filename == video.ADDON_ID + '/' + filename else source.read(entry)
                    target.writestr(entry, value)
            raw = output.getvalue()
            digest = hashlib.sha256(raw).hexdigest()
            name = video.ADDON_ID + '-0.1.0-' + digest + '.zip'
            pair = {name: raw, name + '.sha256': (digest + '  ' + name + '\n').encode()}
            with self.assertRaises(development_download.DownloadError):
                development_download.verify(pair, video=True)

    def test_video_package_is_separate_verified_and_content_addressed(self):
        archive = builder.build(self.root / 'package', ENV, video=True)
        pair = {path.name: path.read_bytes() for path in archive.parent.iterdir()}
        self.assertEqual(development_download.verify(pair, video=True), archive.name)
        self.assertIsNone(development_download.verify(pair))
        second = builder.build(self.root / 'again', ENV, video=True)
        self.assertEqual(archive.read_bytes(), second.read_bytes())
        with self.assertRaises(builder.BuildError):
            builder.build(self.root / 'production', dict(ENV, HOMEFX_TRAKT_ENVIRONMENT='Production'), video=True)
        altered = dict(pair)
        altered[archive.name] = archive.read_bytes() + b'extra'
        with self.assertRaises(development_download.DownloadError):
            development_download.verify(altered, video=True)
