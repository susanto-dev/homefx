"""Real Development video adapter with fabricated grants and isolated profiles."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import io
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import importlib.util
import json
import os
import runpy
import sqlite3
from types import SimpleNamespace
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'addons/plugin.video.homefx'))
sys.path.insert(0, str(ROOT / 'tools'))
from resources.lib import service_runtime, trakt_library, trakt_widget_routes as routes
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
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.factories, [])
        self.assertEqual(self.paths, [])
        self.assertEqual(self.service.requests, [])

    def test_timing_requires_explicit_consent_before_configuration_or_account_access(self):
        (self.install / 'resources/development.json').unlink()
        success, menu = self.invoke()
        self.assertTrue(success)
        self.assertEqual([(url, folder) for url, _, folder in menu.rows if 'time_catalogue' in url],
                         [('plugin://' + video.ADDON_ID + '/?action=time_catalogue', False)])
        success, picker = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        self.assertFalse(any('time_catalogue' in url for url, _, _ in picker.rows))
        for kwargs in ({'confirm': False}, {'abort_on_consent': True}):
            success, screen = self.invoke('?action=time_catalogue', **kwargs)
            self.assertFalse(success)
            [(kind, _, prompt)] = screen.events
            self.assertEqual(kind, 'confirm')
            for text in ('Trakt', '5 lists', '10,000', 'No watch history'):
                self.assertIn(text, prompt)
            self.assertEqual(screen.details, [])
        self.assertFalse(self.invoke('?action=time_catalogue&repeat=1')[0])
        self.assertEqual(self.factories, [])
        self.assertEqual(self.paths, [])
        self.assertEqual(self.service.requests, [])
        self.assertFalse(self.profile.exists())

    def test_list_timing_only_from_menu_with_explicit_consent(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        target, item, folder = menu.rows[-1]
        self.assertEqual((target, item.label, folder), ('plugin://' + video.ADDON_ID + '/?action=time_list',
                                                      'Time one selected list (reads Trakt)', False))
        _, picker = self.invoke('?route=trakt_widget_menu')
        self.assertFalse(any('time_list' in url for url, _, _ in picker.rows))
        self.assertFalse(self.invoke('?action=time_list&ref=synthetic-private')[0])
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            success, screen = self.invoke('?action=time_list', **kwargs)
            self.assertFalse(success)
            [(kind, _, prompt)] = screen.events
            self.assertEqual(kind, 'confirm')
            self.assertIn('Trakt', prompt)
            self.assertIn('No watch history', prompt)
            self.assertEqual(screen.details, [])
        self.assertEqual((self.paths, self.factories, self.service.requests), ([], [], []))
        self.assertFalse(self.profile.exists())

    def test_list_timing_uses_saved_order_excludes_picker_and_reads_one_list(self):
        personal = self.catalogue_fixture()
        personal.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
        respond = self.service.hook

        def delayed(host, method, path):
            self.service.elapsed += 0.25
            return respond(host, method, path)

        def pause(screen):
            self.service.elapsed += delay

        self.service.hook = delayed
        # A long pause expires the list directory cache. Include its refresh in
        # elapsed time, still fetching only the chosen list's contents.
        for choice, source, skipped, delay, gets in ((0, 'synthetic-owner/lists/2', 0, 2, 4),
                                                     (1, 'me/lists/1', 1, 60, 6)):
            start = len(self.service.requests)
            success, screen = self.invoke('?action=time_list', search_answers=[choice], on_search_select=pause)
            self.assertTrue(success)
            self.assert_catalogue_reads(start)
            self.assertEqual(len(self.service.requests) - start, gets)
            items = [urlsplit(r[2]).path for r in self.service.requests[start:] if '/items?' in r[2]]
            self.assertEqual(items, ['/users/' + source + '/items'])
            self.assertEqual([e[0] for e in screen.events], ['confirm', 'open', 'update', 'close',
                                                          'search_select', 'open', 'update', 'close'])
            self.assertEqual(screen.events[4][2], ('List 1', 'List 2'))
            self.assertEqual((screen.rows, screen.ends), ([], [(False, False)]))
            [(_, report)] = screen.details
            self.assertIn(f'List load: {gets * 0.25:.2f} seconds', report)
            self.assertIn(f'Initial lookup: 0.75 seconds. Content load: {(gets - 3) * 0.25:.2f} seconds.', report)
            self.assertIn('Titles: 2. Movies: 1. Shows: 1.', report)
            self.assertIn(f'Unsupported entries skipped: {skipped}', report)
            self.assertNotRegex(repr((screen.events, screen.details)),
                                r'(?i)synthetic|twin|another movie|/users/|plugin://|[a-f0-9]{64}')

    def test_list_timing_can_reach_last_saved_list_beyond_catalogue_limit(self):
        self.assertTrue(self.invoke('?action=connect')[0])

        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': f'Synthetic {i}'} for i in range(10, 109)]

        self.service.hook = directory
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', list(range(100))))[0])
        start = len(self.service.requests)
        success, screen = self.invoke('?action=time_catalogue')
        self.assertFalse(success)
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', '/users/settings', None)])
        [(_, message)] = screen.details
        self.assertIn('Content load failed.', message)
        self.assertIn('Open one selected list instead.', message)
        self.assertNotIn('shared wait', message)
        start = len(self.service.requests)
        success, screen = self.invoke('?action=time_list', search_answers=[99])
        self.assertTrue(success)
        self.assertEqual(screen.events[4][2], tuple(f'List {i}' for i in range(1, 101)))
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 4)
        self.assertEqual(urlsplit(self.service.requests[-1][2]).path, '/users/synthetic-owner/lists/2/items')

    def test_list_timing_distinguishes_no_selection_from_empty_and_unsupported(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        success, screen = self.invoke('?action=time_list')
        self.assertFalse(success)
        self.assertIn('No selected lists', screen.details[0][1])
        self.assertNotIn('search_select', [e[0] for e in screen.events])
        self.assertTrue(self.invoke('?action=choose')[0])
        rows = []
        self.service.hook = lambda host, method, path: (200, rows) if '/items?' in path else None
        for skipped in (0, 1):
            success, screen = self.invoke('?action=time_list', search_answers=[0])
            self.assertTrue(success)
            [(_, report)] = screen.details
            self.assertIn('No supported titles', report)
            self.assertIn('Titles: 0. Movies: 0. Shows: 0.', report)
            self.assertIn('Movies: 0 released, 0 upcoming, 0 date unknown.', report)
            self.assertIn('Shows: 0 premiered, 0 upcoming, 0 date unknown.', report)
            self.assertIn(f'Unsupported entries skipped: {skipped}', report)
            rows.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})

    def test_list_timing_back_invalid_choice_and_shutdown_never_fetch_titles(self):
        self.catalogue_fixture()
        for answer, abort in ((-1, False), (True, False), (2, False), (0, True)):
            start = len(self.service.requests)
            success, screen = self.invoke('?action=time_list', search_answers=[answer],
                                          on_search_select=lambda s: setattr(s, 'abort', abort))
            self.assertFalse(success)
            self.assertEqual(screen.details, [])
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertEqual(len(self.service.requests) - start, 3)
            self.assertFalse(any('/items?' in r[2] for r in self.service.requests[start:]))

    def test_list_timing_rechecks_selection_at_picker_and_account_after_read(self):
        self.catalogue_fixture()

        def reorder(screen):
            self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))

        start = len(self.service.requests)
        success, screen = self.invoke('?action=time_list', search_answers=[0], on_search_select=reorder)
        self.assertFalse(success)
        self.assertFalse(any('/items?' in r[2] for r in self.service.requests[start:]))
        self.assertIn('Content load failed.', screen.details[0][1])
        self.assertIn('changed', screen.details[0][1])

        def disconnect_on_close(screen):
            screen.on_close = lambda: self.invoke('?action=disconnect')

        success, screen = self.invoke('?action=time_list', search_answers=[0], on_search_select=disconnect_on_close)
        self.assertFalse(success)
        self.assertEqual(screen.events.count(('close',)), 2)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Titles:', repr(screen.details))

    def test_list_timing_cancellation_or_later_page_failure_discards_counts(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])

        def cancel_read(screen):
            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)

        for cancel in (True, False):
            start = len(self.service.requests)
            self.service.fail_later_page = not cancel
            success, screen = self.invoke('?action=time_list', search_answers=[1],
                                          on_search_select=cancel_read if cancel else None)
            self.assertFalse(success)
            self.assert_catalogue_reads(start)
            self.assertEqual(len(self.service.requests) - start, 4 if cancel else 5)
            self.assertEqual(screen.events.count(('close',)), 2)
            if cancel:
                self.assertEqual(screen.details, [])
            else:
                self.assertEqual(len(screen.details), 1)
                self.assertIn('Content load failed.', screen.details[0][1])
                self.assertNotRegex(repr(screen.details), r'List load|Titles:|synthetic|/users/|seconds|Initial lookup:')

    def test_timing_is_one_complete_read_per_confirmation_and_aggregate_only(self):
        personal = self.catalogue_fixture()
        personal.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})
        respond = self.service.hook
        def delayed(host, method, path):
            self.service.elapsed += 0.25
            return respond(host, method, path)
        self.service.hook = delayed
        for _ in range(2):
            start = len(self.service.requests)
            before = len(self.factories)
            success, screen = self.invoke('?action=time_catalogue')
            self.assertTrue(success)
            self.assertEqual(len(self.factories), before + 1)
            self.assert_catalogue_reads(start)
            self.assertEqual(len(self.service.requests) - start, 5)
            self.assertEqual([e[0] for e in screen.events], ['confirm', 'open', 'update', 'close'])
            self.assertEqual(screen.rows, [])
            self.assertEqual(screen.ends, [(False, False)])
            [(_, report)] = screen.details
            self.assertIn('Catalogue load: 1.25 seconds', report)
            # Catalogue lookup resolves account-bound folders. Only the load reads the two indexes.
            self.assertIn('Initial lookup: 0.25 seconds. Content load: 1.00 seconds.', report)
            self.assertIn('Distinct titles: 3. Movies: 2. Shows: 1.', report)
            # The show is shared. A movie with the same numeric ID belongs only to one list.
            self.assertIn('Shared (2+ lists): 1. Only in one list: 2.', report)
            self.assertIn('Unsupported entries skipped: 1', report)
            self.assertIn('skin drawing', report)
            for private in ('Twin', 'Another movie', 'Synthetic', 'synthetic', 'trakt.tv',
                            '/users/', str(self.profile), 'plugin://'):
                self.assertNotIn(private, repr(screen.events) + repr(screen.details))
            for path in self.profile.rglob('*'):
                if path.is_file():
                    self.assertNotIn(b'1.25 seconds', path.read_bytes())
                    self.assertNotIn(b'Initial lookup:', path.read_bytes())

    def test_timing_empty_lists_report_zero_memberships_without_extra_reads(self):
        self.catalogue_fixture()
        start = len(self.service.requests)
        self.service.hook = lambda host, method, path: (200, []) if '/items?' in path else None
        success, screen = self.invoke('?action=time_catalogue')
        self.assertTrue(success)
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 5)
        [(_, report)] = screen.details
        self.assertIn('No supported titles', report)
        self.assertIn('Distinct titles: 0. Movies: 0. Shows: 0.', report)
        self.assertIn('Shared (2+ lists): 0. Only in one list: 0.', report)
        self.assertIn('Movies: 0 released, 0 upcoming, 0 date unknown.', report)
        self.assertIn('Shows: 0 premiered, 0 upcoming, 0 date unknown.', report)

    @patch('resources.lib.trakt_views._now')
    def test_timing_counts_movie_midnight_and_shared_show_premiere_once_per_title(self, clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-01'
        personal[1]['show']['first_aired'] = '2026-01-01T01:00:01+01:00'
        personal.append({'type': 'show', 'show': {'ids': {'trakt': 32}, 'title': 'Private undated show'}})
        for instant, released, premiered in (
                ('2025-12-31T23:59:59+00:00', 0, 0),
                ('2026-01-01T00:00:00+00:00', 1, 0),
                ('2026-01-01T00:00:01+00:00', 1, 1)):
            with self.subTest(instant=instant):
                clock.return_value = datetime.fromisoformat(instant)
                start = len(self.service.requests)
                success, screen = self.invoke('?action=time_catalogue')
                self.assertTrue(success)
                self.assert_catalogue_reads(start)
                self.assertEqual(len(self.service.requests) - start, 5)
                [(_, report)] = screen.details
                self.assertIn('Distinct titles: 4. Movies: 2. Shows: 2.', report)
                self.assertIn('Shared (2+ lists): 1. Only in one list: 3.', report)
                self.assertIn(f'Movies: {released} released, {1 - released} upcoming, 1 date unknown.', report)
                self.assertIn(f'Shows: {premiered} premiered, {1 - premiered} upcoming, 1 date unknown.', report)
                self.assertNotRegex(repr((screen.details, screen.events)), r'Twin|Private undated|Another movie|2026-01')
                start = len(self.service.requests)
                success, screen = self.invoke('?action=time_list', search_answers=[0])
                self.assertTrue(success)
                self.assert_search_list_reads(start, 'me/lists/1')
                [(_, report)] = screen.details
                self.assertIn('Titles: 3. Movies: 1. Shows: 2.', report)
                self.assertIn(f'Movies: {released} released, {1 - released} upcoming, 0 date unknown.', report)
                self.assertIn(f'Shows: {premiered} premiered, {1 - premiered} upcoming, 1 date unknown.', report)
                self.assertNotRegex(repr((screen.details, screen.events)), r'Twin|Private undated|Another movie|2026-01')

    def test_timing_malformed_membership_or_date_suppresses_the_entire_report(self):
        self.catalogue_fixture()
        catalogue = trakt_library.Library.widget_catalogue

        def damage_last_row(library, feed, ref):
            result = catalogue(library, feed, ref)
            last = result['items'][-1]
            if value is None:
                del last[field]
            else:
                last[field] = value
            return result

        with patch.object(trakt_library.Library, 'widget_catalogue', damage_last_row):
            invalid = {'list_count': (None, 0, 6, True, 1.0, 'synthetic-private'),
                       'release_status': (None, False, 'unknown_date', 'synthetic-private')}
            for field, values in invalid.items():
                for value in values:
                    with self.subTest(field=field, value=value):
                        start = len(self.service.requests)
                        success, screen = self.invoke('?action=time_catalogue')
                        self.assertFalse(success)
                        self.assertEqual(len(self.service.requests) - start, 5)
                        self.assertEqual(screen.events.count(('close',)), 1)
                        [(_, message)] = screen.details
                        self.assertIn('Content load failed. The view could not be loaded safely.', message)
                        self.assertIn('Local connection status (no network)', message)
                        self.assertNotRegex(message, r'seconds|Distinct titles:|synthetic')

    def test_list_timing_invalid_date_suppresses_every_count_and_time(self):
        self.catalogue_fixture()
        load = trakt_library.Library.widget_list
        def bad_date(library, ref):
            result = load(library, ref)
            result['items'][-1]['release_status'] = 'synthetic-private'
            return result
        start = len(self.service.requests)
        with patch.object(trakt_library.Library, 'widget_list', bad_date):
            ok, screen = self.invoke('?action=time_list', search_answers=[0])
        self.assertFalse(ok)
        self.assert_search_list_reads(start, 'me/lists/1')
        [(_, message)] = screen.details
        self.assertIn('Content load failed.', message)
        self.assertNotRegex(message, r'seconds|Titles:|Movies:|Shows:|synthetic')

    def test_timing_rejects_invalid_clock_samples_without_partial_measurements(self):
        self.catalogue_fixture()
        for action, ticks, gets in (('time_catalogue', [0, float('nan'), 2], 1),
                                    ('time_catalogue', [1, 3, 2], 5),
                                    ('time_catalogue', [-1e308, 0.0, 1e308], 5),
                                    ('time_list', [False, 1, 2, 3], 0),
                                    ('time_list', [-1e308, 1e308, 1e308, 1e308], 3),
                                    ('time_list', [0, 2, 1, 3], 3),
                                    ('time_list', [0, 1, 2, float('inf')], 4)):
            with self.subTest(action=action, ticks=ticks):
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=' + action, search_answers=[0], timing_clock=iter(ticks).__next__)
                self.assertFalse(ok)
                self.assert_catalogue_reads(start)
                self.assertEqual(len(self.service.requests) - start, gets)
                if gets == 3:
                    self.assert_search_list_reads(start)
                [(_, message)] = screen.details
                self.assertIn('failed.', message)
                self.assertNotRegex(message.lower(), r'seconds|titles:|movies:|shows:|synthetic|\bnan\b|\binf\b')

    def test_timing_missing_selection_identifies_stage_before_any_item_read(self):
        self.catalogue_fixture()
        self.service.hook = lambda host, method, path: (200, []) if '/likes/lists?' in path else None
        for action, stage in (('time_list', 'Initial lookup'), ('time_catalogue', 'Content load')):
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=' + action)
            self.assertFalse(ok)
            self.assert_search_list_reads(start)
            [(_, message)] = screen.details
            self.assertIn(stage + ' failed.', message)
            self.assertIn('Check saved lists', message)
            self.assertNotRegex(message, r'seconds|Titles:|Synthetic|/users/|plugin://|[a-f0-9]{64}')
            self.assertNotIn('search_select', [e[0] for e in screen.events])

    def test_timing_content_limit_blocks_next_lookup_until_manual_retry(self):
        self.catalogue_fixture()
        original = self.service.hook
        self.service.hook = lambda host, method, path: (429, {'error': 'private quota'}) if '/items?' in path else None
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=time_list', search_answers=[1])
        self.assertFalse(ok)
        self.assert_search_list_reads(start, 'synthetic-owner/lists/2')
        self.service.hook = original
        start = len(self.service.requests)
        ok, blocked = self.invoke('?action=time_catalogue')
        self.assertFalse(ok)
        self.assertEqual(len(self.service.requests), start)
        for result, stage in ((screen, 'Content load'), (blocked, 'Initial lookup')):
            [(_, message)] = result.details
            self.assertIn(stage + ' failed.', message)
            self.assertIn('Local connection status (no network)', message)
            self.assertIn('Do not retry', message)
            self.assertNotRegex(message, r'private quota|seconds|Titles:|Synthetic|/users/|plugin://|[a-f0-9]{64}')
            self.assertNotIn(str(self.profile), message)
        self.assert_wait('60 seconds remaining', self.service.wall())
        self.service.elapsed += 61
        ok, recovered = self.invoke('?action=time_catalogue')
        self.assertTrue(ok)
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 5)
        self.assertIn('Distinct titles: 3.', recovered.details[0][1])

    def test_timing_cancel_during_request_closes_once_and_suppresses_report(self):
        self.catalogue_fixture()
        start = len(self.service.requests)
        def configure(screen):
            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
        success, screen = self.invoke('?action=time_catalogue', setup_screen=configure)
        self.assertFalse(success)
        self.assertEqual(screen.events.count(('close',)), 1)
        self.assertEqual(screen.details, [])
        self.assertEqual(len(self.service.requests) - start, 1)
        self.assert_catalogue_reads(start)

    def test_timing_guard_after_progress_closes_discards_stale_counts(self):
        self.catalogue_fixture()
        def configure(screen):
            screen.on_close = lambda: self.invoke('?action=disconnect')
        success, screen = self.invoke('?action=time_catalogue', setup_screen=configure)
        self.assertFalse(success)
        self.assertEqual(len(screen.details), 1)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Distinct titles', repr(screen.details))

    def test_timing_disconnected_or_failed_never_logs_in_or_exposes_error_text(self):
        success, screen = self.invoke('?action=time_catalogue')
        self.assertFalse(success)
        self.assertEqual(self.service.requests, [])
        self.assertNotIn('seconds', repr(screen.details))
        self.catalogue_fixture()
        start = len(self.service.requests)
        def fail(host, method, path):
            if '/lists/2/items?' in path:
                return 503, {'error': 'private account https://example.invalid/private'}
        self.service.hook = fail
        success, screen = self.invoke('?action=time_catalogue')
        self.assertFalse(success)
        self.assert_catalogue_reads(start)
        self.assertEqual(len(screen.details), 1)
        self.assertEqual(screen.events.count(('close',)), 1)
        for private in ('Distinct titles', 'seconds', 'private account', 'https://', 'Synthetic',
                        'synthetic', str(self.profile)):
            self.assertNotIn(private, repr(screen.details))

    def test_search_menu_and_input_cancellation_need_no_config_profile_or_network(self):
        (self.install / 'resources/development.json').unlink()
        success, menu = self.invoke()
        self.assertTrue(success)
        actions = {item.label: (target, folder) for target, item, folder in menu.rows
                   if item.label.startswith(('Search ', 'Find '))}
        self.assertEqual(actions, {
            'Find in Continue watching (reads Trakt history)': (
                'plugin://' + video.ADDON_ID + '/?action=find_continue', False),
            'Find saved list by name (local match)': ('plugin://' + video.ADDON_ID + '/?action=find_list', False),
            'Search movies (Trakt metadata)': ('plugin://' + video.ADDON_ID + '/?action=search_movies', False),
            'Search shows (Trakt metadata)': ('plugin://' + video.ADDON_ID + '/?action=search_shows', False),
            'Search one saved list (local match)': ('plugin://' + video.ADDON_ID + '/?action=search_list', False),
            'Search selected lists (local match)': ('plugin://' + video.ADDON_ID + '/?action=search_catalogue', False),
        })
        for action in ('search_movies', 'search_shows', 'search_catalogue', 'search_list', 'find_list'):
            for text in ('', '   ', 'x' * 129, 'synthetic\x00query'):
                with self.subTest(action=action, valid=not text.strip()):
                    success, screen = self.invoke('?action=' + action, search_text=text)
                    self.assertFalse(success)
                    self.assertEqual(screen.ends, [])
                    self.assertEqual(screen.rows, [])
                    self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
                    if not text.strip():
                        self.assertEqual(screen.details, [])
        self.assertEqual(self.factories, [])
        self.assertEqual(self.paths, [])
        self.assertEqual(self.service.requests, [])
        self.assertFalse(self.profile.exists())

    def catalogue_fixture(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])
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

    def test_find_list_distinguishes_no_selection_no_match_and_unavailable_navigation(self):
        ok, screen = self.invoke('?action=find_list', search_text='private', navigation=False)
        self.assertFalse(ok)
        self.assertFalse(any(event[0] == 'input' for event in screen.events))
        self.assertEqual((self.paths, self.factories, self.service.requests), ([], [], []))
        self.assertTrue(self.invoke('?action=connect')[0])
        for selected, message in ((False, 'No saved lists'), (True, 'No matching saved lists')):
            if selected:
                self.assertTrue(self.invoke('?action=choose')[0])
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=find_list', search_text='Private absent name')
            self.assertTrue(ok)
            self.assert_search_list_reads(start)
            self.assertIn(message, screen.details[0][1])
            self.assertNotIn('Private absent name', repr((screen.events, screen.details)))
            self.assertFalse(any(event[0] == 'search_select' for event in screen.events))
            self.assertEqual(screen.folders, [])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'private absent name', path.read_bytes().lower())

    def test_find_list_reopens_each_existing_folder_only_after_explicit_choice(self):
        self.catalogue_fixture()
        for choice, route in enumerate(('trakt_browse_sources', 'trakt_show_sources', 'trakt_movie_sources')):
            with self.subTest(route=route):
                ok, sources = self.invoke('?route=' + route)
                self.assertTrue(ok)
                expected = sources.rows[1][0]
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=find_list', search_text='  LiKeD  ', search_answers=[0, choice])
                self.assertTrue(ok)
                self.assert_search_list_reads(start)
                matches, actions = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(matches[2], ('List 2 — Synthetic liked a',))
                self.assertEqual(actions[2], ('Browse titles (20 per page)', 'Browse shows',
                                              'Movie progress views (reads Trakt history)'))
                self.assertEqual((screen.rows, screen.ends, screen.details, screen.folders), ([], [], [], [expected]))
                self.assertNotIn('LiKeD', repr((screen.events, screen.folders)))
                start = len(self.service.requests)
                ok, opened = self.invoke('?' + urlsplit(screen.folders[0]).query)
                self.assertTrue(ok)
                self.assert_search_list_reads(start, 'synthetic-owner/lists/2' if choice != 2 else None)
                if choice == 2:
                    filters = {routes.parse(urlsplit(url).query)[1]['filter'] for url, _, _ in opened.rows}
                    self.assertEqual(filters, set(routes.MOVIE_FILTERS))
                else:
                    self.assertEqual(len(opened.rows), 2 if choice == 0 else 1)
                    self.assertTrue(any('Twin + Moon' in item.label for _, item, _ in opened.rows))

    def test_find_list_keeps_saved_positions_back_focus_and_literal_private_match(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        names = ['[B]Straße+Films', 'Straße Films', '[B]Straße+Films', 'Unselected Straße+Films']
        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': name} for i, name in enumerate(names, 1)]
        self.service.hook = directory
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [2, 1, 0]))[0])
        expected = self.invoke('?route=trakt_browse_sources')[1].rows[0][0]
        query = 'STRASSE+Fi'
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=find_list', search_text=query, search_answers=[1, -1, 0, 0])
        self.assertTrue(ok)
        self.assert_search_list_reads(start)
        first, _, back, _ = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(first[2], ('List 1 — (B)Straße+Films', 'List 3 — (B)Straße+Films'))
        self.assertEqual(back[2:], (first[2], 1))
        self.assertEqual(screen.folders, [expected])
        self.assertNotIn(query.casefold(), repr((screen.folders, screen.details)).casefold())
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.lower().encode(), path.read_bytes().lower())

    def test_find_list_back_invalid_choice_and_abort_do_not_open_a_folder(self):
        self.catalogue_fixture()
        def abort_action(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                screen.abort = True
        for answers in ([-1], [False], [2], [0, True], [0, 3], [0, 0]):
            with self.subTest(answers=answers):
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=find_list', search_text='synthetic', search_answers=answers,
                    on_search_select=abort_action if answers == [0, 0] else None)
                self.assertEqual(ok, answers == [-1])
                self.assert_search_list_reads(start)
                self.assertEqual(screen.folders, [])
                if answers == [-1]:
                    self.assertEqual(screen.details, [])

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

    def test_find_list_cancelled_or_failed_index_does_not_show_partial_matches(self):
        self.catalogue_fixture()
        for cancel in (True, False):
            start = len(self.service.requests)
            ok, result = self.invoke('?action=find_list', search_text='personal',
                                     setup_screen=self.interrupted_list_index(cancel))
            self.assertFalse(ok)
            self.assert_search_list_reads(start)
            self.assertEqual(result.events.count(('close',)), 1)
            self.assertFalse(any(event[0] == 'search_select' for event in result.events))
            self.assertEqual(result.folders, [])
            self.assertEqual(bool(result.details), not cancel)
            self.assertNotRegex(repr(result.details), r'private upstream|Synthetic personal')

    def test_find_list_rechecks_selection_and_account_after_both_dialogs(self):
        self.catalogue_fixture()
        def reorder(screen):
            self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
        def disconnect(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                self.assertTrue(self.invoke('?action=disconnect')[0])
        for callback, answers in ((reorder, [0]), (disconnect, [0, 0])):
            ok, screen = self.invoke('?action=find_list', search_text='synthetic', search_answers=answers,
                                     on_search_select=callback)
            self.assertFalse(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), len(answers))
            self.assertIn('changed', screen.details[0][1])
            self.assertEqual(screen.folders, [])

    def test_search_list_distinguishes_no_selection_no_match_and_unsupported_entries(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        success, screen = self.invoke('?action=search_list', search_text='missing')
        self.assertTrue(success)
        self.assertNotIn('search_select', [e[0] for e in screen.events])
        self.assertIn('No entries', screen.details[0][1])
        self.assertTrue(self.invoke('?action=choose')[0])
        rows = [{'type': 'movie', 'movie': {'ids': {'trakt': 20}, 'title': 'Another movie'}}]
        self.service.hook = lambda host, method, path: (200, rows) if '/items?' in path else None
        for expected, message in ((True, 'No entries'), (False, 'not supported')):
            start = len(self.service.requests)
            success, screen = self.invoke('?action=search_list', search_text='missing', search_answers=[0])
            self.assertEqual(success, expected)
            self.assert_search_list_reads(start, 'me/lists/1')
            self.assertIn(message, screen.details[0][1])
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            rows.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})

    def test_search_list_picker_back_and_invalid_answers_never_load_titles(self):
        self.catalogue_fixture()
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
        for answer in (-1, False, 2):
            with self.subTest(answer=answer):
                start = len(self.service.requests)
                success, screen = self.invoke('?action=search_list', search_text='twin', search_answers=[answer])
                self.assertFalse(success)
                self.assert_search_list_reads(start)
                [picker] = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(picker[1:3], ('Search one saved list',
                    ('List 1 — Synthetic liked a', 'List 2 — Synthetic personal a')))
                if answer == -1:
                    self.assertEqual(screen.details, [])

    def test_search_list_beyond_combined_limit_matches_last_page_and_keeps_query_private(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])

        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': f'Synthetic {i}'} for i in range(10, 15)]

        self.service.hook = directory
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', list(range(6))))[0])
        start = len(self.service.requests)
        query = '  GeD SyNtheTic 10  '
        success, screen = self.invoke('?action=search_list', search_text=query, search_answers=[5, 0, -1])
        self.assertTrue(success)
        self.assert_search_list_reads(start, 'synthetic-owner/lists/2', 2)
        picker, results, back = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(picker[2][-1], 'List 6 — Synthetic liked a')
        self.assertEqual(results[2], ('Movie — Paged synthetic 100 — 2020-01-01 UTC', 'Filter results…'))
        self.assertEqual(back[-1], 0)
        self.assertIn('Paged synthetic 100', screen.details[0][1])
        self.assertEqual((screen.rows, screen.ends, screen.folders), ([], [], []))
        self.assertNotIn(query.strip(), repr((screen.events, screen.details, self.service.requests[start:])))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.strip().encode(), path.read_bytes())

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_search_list_filters_use_chosen_titles_and_show_details_without_navigation(self, _clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-01'
        personal[1]['show']['first_aired'] = '2025-12-31T19:00:01-05:00'
        personal.append({'type': 'movie', 'movie': {'ids': {'trakt': 30}, 'title': 'Twin unknown'}})
        start = len(self.service.requests)
        success, screen = self.invoke('?action=search_list', search_text='twin',
            search_answers=[0, 3, 4, 0, 1, 5, -1])
        self.assertTrue(success)
        self.assert_search_list_reads(start, 'me/lists/1')
        _, _, filters, upcoming, back, _, unknown = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(filters[2], ('All (3)', 'Movies (2)', 'Shows (1)', 'Released — newest first (1)',
                                      'Upcoming — soonest first (1)', 'Date unknown (1)'))
        self.assertEqual(upcoming[2], ('Show — Twin + Moon (2002) — 2026-01-01 UTC', 'Filter results…'))
        self.assertEqual(unknown[2], ('Movie — Twin unknown — Date unknown', 'Filter results…'))
        self.assertEqual(back, upcoming)
        self.assertIn(upcoming[2][0], screen.details[0][1])
        self.assertEqual(screen.folders, [])

    def test_search_list_rejects_changed_selection_before_fetch_and_disconnect_before_details(self):
        self.catalogue_fixture()

        def reorder(screen):
            self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

        start = len(self.service.requests)
        success, screen = self.invoke('?action=search_list', search_text='twin',
                                      search_answers=[0], on_search_select=reorder)
        self.assertFalse(success)
        self.assertFalse(any('/items?' in r[2] for r in self.service.requests[start:]))
        self.assertIn('changed', screen.details[0][1])

        def disconnect(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                self.assertTrue(self.invoke('?action=disconnect')[0])

        success, screen = self.invoke('?action=search_list', search_text='twin',
                                      search_answers=[0, 0], on_search_select=disconnect)
        self.assertFalse(success)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Twin', repr(screen.details))
        self.assertEqual(screen.folders, [])

    def test_search_list_cancel_or_failed_second_page_never_shows_partial_matches(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])

        def cancel_read(screen):
            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)

        for cancel in (True, False):
            start = len(self.service.requests)
            self.service.fail_later_page = not cancel
            success, screen = self.invoke('?action=search_list', search_text='paged',
                search_answers=[1], on_search_select=cancel_read if cancel else None)
            self.assertFalse(success)
            self.assert_search_list_reads(start, 'synthetic-owner/lists/2', 1 if cancel else 2)
            self.assertEqual(screen.events.count(('close',)), 2)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            self.assertNotIn('Paged synthetic', repr((screen.events, screen.details)))
            self.assertEqual((screen.rows, screen.ends, screen.folders), ([], [], []))

    def test_catalogue_search_matches_locally_without_sending_or_saving_the_query(self):
        self.catalogue_fixture()
        start = len(self.service.requests)
        query = '  WiN + mOO  '
        success, screen = self.invoke('?action=search_catalogue', search_text=query, search_answers=[1, 0, -1])
        self.assertTrue(success)
        self.assertEqual(screen.rows, [])
        self.assertEqual(screen.ends, [])
        dialogs = [event for event in screen.events if event[0] == 'search_select']
        self.assertEqual(dialogs[0][2], ('Movie — Twin + Moon (2001) — Selected lists: 1 — Date unknown',
                                        'Show — Twin + Moon (2002) — Selected lists: 2 — Date unknown',
                                        'Filter results…'))
        self.assertEqual(dialogs[-1][-1], 1)
        self.assertIn('Show — Twin + Moon (2002)', str(screen.details))
        self.assert_catalogue_reads(start)
        reads = [req[2] for req in self.service.requests[start:] if '/items?' in req[2]]
        self.assertEqual(len(reads), 2)
        self.assertNotIn(query.strip(), repr(screen.events) + repr(screen.details) + repr(reads))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.strip().encode(), path.read_bytes())

    def test_local_search_filters_and_explicit_folder_navigation_keep_query_private(self):
        personal = self.catalogue_fixture()
        query = 'WiN + mOO'
        for group, action, expected in [(1, 1, 'trakt_catalogue_lists'), (3, 1, 'trakt_catalogue_lists'),
                                        (2, 2, 'trakt_seasons')]:
            with self.subTest(group=group):
                start = len(self.service.requests)
                success, screen = self.invoke('?action=search_catalogue', search_text=query,
                                              search_answers=[2, group, 0, action])
                self.assertTrue(success)
                self.assertEqual(screen.rows, [])
                self.assertEqual(screen.ends, [])
                dialogs = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(dialogs[1][2], ('All (2)', 'Movies (1)', 'Shows (1)', 'Shared (1)',
                                                 'Only in one list (1)', 'Date unknown (2)'))
                self.assertEqual(len(dialogs[2][2]), 2)
                self.assertEqual(dialogs[3][2][:2], ('Title details', 'Show containing lists'))
                self.assertEqual('Browse seasons (reads Trakt history)' in dialogs[3][2], group != 1)
                self.assert_catalogue_reads(start)
                self.assertEqual(len(self.service.requests) - start, 5)
                [url] = screen.folders
                self.assertTrue(url.startswith('plugin://' + video.ADDON_ID + '/?'))
                self.assertNotIn(query, repr(screen.events) + url + repr(self.service.requests[start:]))
                self.assertNotIn('Twin', url)
                route, params = routes.parse(urlsplit(url).query)
                self.assertEqual(route, expected)
                self.assertEqual(set(params), {'ref', 'item', 'feed'} if action == 1 else {'ref', 'item'})
                success, folder = self.invoke('?' + urlsplit(url).query)
                self.assertTrue(success)
                self.assertEqual(len(folder.rows), 2 if group == 3 else 1)
                if action == 1:
                    self.assert_catalogue_reads(start)
                else:
                    self.assertTrue(any('/progress/watched' in r[2] for r in self.service.requests[start:]))
        personal.pop()
        self.assertFalse(self.invoke('?' + urlsplit(url).query)[0])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_local_date_groups_order_equal_instants_and_keep_unknown_dates(self, clock):
        personal = self.catalogue_fixture()
        for number, (title, kind, date) in enumerate((
                ('A', 'movie', '2025-12-30'),
                ('C', 'show', '2025-12-31T19:00:00-05:00'),
                ('B', 'movie', '2026-01-01'),
                ('D', 'movie', '2026-01-02'),
                ('F', 'show', '2025-12-31T19:00:01-05:00'),
                ('E', 'show', '2026-01-01T00:00:01Z'),
                ('G', 'movie', '2026-02-30'),
                ('H', 'show', None)), 100):
            media = {'ids': {'trakt': number}, 'title': 'Match ' + title}
            if date is not None:
                media['released' if kind == 'movie' else 'first_aired'] = date
            personal.append({'type': kind, kind: media})
        start = len(self.service.requests)

        def cross_premiere(screen):
            clock.return_value = datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc)

        # Change groups, inspect the second tied premiere, then Back from the filter picker.
        success, screen = self.invoke('?action=search_catalogue', search_text='match',
            search_answers=[8, 4, 3, 5, 1, 0, 3, -1, 3, 6, -1], on_search_select=cross_premiere)
        self.assertTrue(success)
        dialogs = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(dialogs[1][2], ('All (8)', 'Movies (4)', 'Shows (4)', 'Only in one list (8)',
                                         'Released — newest first (3)', 'Upcoming — soonest first (3)',
                                         'Date unknown (2)'))
        for index, order in ((2, 'BCA'), (4, 'EFD'), (10, 'GH')):
            self.assertEqual([label.split(' — ')[1] for label in dialogs[index][2][:-1]],
                             ['Match ' + letter for letter in order])
        self.assertTrue(dialogs[2][2][1].endswith('2026-01-01 UTC'))
        self.assertTrue(dialogs[4][2][1].endswith('2026-01-01 UTC'))
        self.assertIn(dialogs[4][2][1], screen.details[0][1])
        self.assertEqual(dialogs[6][-1], 1)
        self.assertEqual(dialogs[7][-1], 5)
        self.assertEqual(dialogs[8][-1], 3)
        self.assertTrue(all(label.endswith('Date unknown') for label in dialogs[10][2][:-1]))
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 5)
        # The open picker keeps the loaded snapshot. A fresh search sees both premieres as released.
        success, fresh = self.invoke('?action=search_catalogue', search_text='match', search_answers=[8, 4, -1])
        self.assertTrue(success)
        refreshed = [e for e in fresh.events if e[0] == 'search_select']
        self.assertEqual(refreshed[1][2][-3:], ('Released — newest first (5)', 'Upcoming — soonest first (1)',
                                                'Date unknown (2)'))
        self.assertEqual(refreshed[2][2][:2], dialogs[4][2][:2])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_date_sorted_search_keeps_original_show_for_folder_and_rejects_stale_choice(self, _clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-03'
        personal[1]['show']['first_aired'] = '2026-01-02T01:00:00Z'
        start = len(self.service.requests)
        # The show and movie share a numeric ID. The show sorts first only in Upcoming.
        kwargs = dict(search_text='twin', search_answers=[2, 5, 0, 1])
        success, screen = self.invoke('?action=search_catalogue', **kwargs)
        self.assertTrue(success)
        dialogs = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(dialogs[1][2][5:], ('Upcoming — soonest first (2)',))
        self.assertTrue(dialogs[2][2][0].startswith('Show — Twin'))
        [target] = screen.folders
        self.assertNotIn('twin', target.lower())
        success, folder = self.invoke('?' + urlsplit(target).query)
        self.assertTrue(success)
        self.assertEqual(len(folder.rows), 2)
        self.assert_catalogue_reads(start)

        def change_selection(dialog):
            if dialog.events[-1][1] == 'Selected title':
                self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [0]))

        success, stale = self.invoke('?action=search_catalogue', on_search_select=change_selection, **kwargs)
        self.assertFalse(success)
        self.assertFalse(stale.folders)
        self.assertNotIn('Twin', repr(stale.details))

    def test_local_search_without_navigation_only_displays_details(self):
        self.catalogue_fixture()
        success, screen = self.invoke('?action=search_catalogue', search_text='twin',
                                      search_answers=[0, -1], navigation=False)
        self.assertTrue(success)
        self.assertEqual(screen.folders, [])
        self.assertIn('Twin + Moon', screen.details[0][1])

    def test_development_entry_sends_one_validated_command_for_the_filtered_show(self):
        self.catalogue_fixture()
        start = len(self.service.requests)
        screen = VideoScreen(self.service)
        commands = []
        answers = iter([2, 2, 0, 1])
        screen.input = lambda heading: 'WiN + mOO'
        screen.select = lambda heading, labels, preselect: next(answers)
        addon = SimpleNamespace(getAddonInfo=lambda key: {'id': video.ADDON_ID, 'path': str(self.install)}[key])
        def factory(profile, client_id, redirect_uri, *, cancelled):
            return service_runtime.build_trakt(profile, client_id, redirect_uri,
                cancelled=cancelled, clock=self.service.wall,
                monotonic=lambda: self.service.elapsed, connection_factory=self.service)
        def dispatch(*args, **kwargs):
            # runpy supplies a script path at argv[0]. Kodi supplies its plugin URL.
            self.assertTrue(video.run(['plugin://' + video.ADDON_ID + '/', *args[0][1:]],
                                      *args[1:], **kwargs, runtime_factory=factory))
        modules = {
            'resources.lib.development_video': SimpleNamespace(run=dispatch),
            'xbmc': SimpleNamespace(Monitor=lambda: screen, executebuiltin=commands.append),
            'xbmcaddon': SimpleNamespace(Addon=lambda: addon),
            'xbmcgui': SimpleNamespace(Dialog=lambda: screen, DialogProgress=lambda: screen, ListItem=screen.item),
            'xbmcplugin': screen,
            'xbmcvfs': SimpleNamespace(translatePath=lambda path: str(self.profile)),
        }
        argv = ['plugin://' + video.ADDON_ID + '/', '1', '?action=search_catalogue']
        with patch.dict(sys.modules, modules), patch.object(sys, 'argv', argv):
            runpy.run_path(str(ROOT / 'addons/plugin.video.homefx.development/default.py'), run_name='__main__')
        [command] = commands
        target = command[len('Container.Update('):-1]
        route, params = routes.parse(urlsplit(target).query)
        self.assertEqual(route, 'trakt_catalogue_lists')
        self.assertEqual(params['feed'], 'catalogue_all')
        self.assertEqual(command, 'Container.Update(' + routes.url(route, addon_id=video.ADDON_ID, **params) + ')')
        self.assertNotIn('WiN + mOO', command)
        success, folder = self.invoke('?' + urlsplit(target).query)
        self.assertTrue(success)
        self.assertEqual(len(folder.rows), 2)
        self.assert_catalogue_reads(start)

    def test_local_search_account_change_inside_action_prevents_navigation(self):
        self.catalogue_fixture()
        def disconnect(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                self.assertTrue(self.invoke('?action=disconnect')[0])
        success, screen = self.invoke('?action=search_catalogue', search_text='twin',
                                      search_answers=[1, 2], on_search_select=disconnect)
        self.assertFalse(success)
        self.assertEqual(screen.folders, [])
        self.assertNotIn('Twin', repr(screen.details))

    def test_catalogue_containing_lists_round_trip_through_development_routes(self):
        personal = self.catalogue_fixture()
        start = len(self.service.requests)
        def open_url(url):
            success, screen = self.invoke('?' + urlsplit(url).query)
            self.assertTrue(success)
            return screen
        def action(item, label):
            command = dict(item.actions)[label]
            self.assertTrue(command.startswith('Container.Update(plugin://' + video.ADDON_ID + '/?'))
            return command[len('Container.Update('):-1]
        choices = open_url('?route=trakt_catalogue_sources')
        views = {routes.parse(urlsplit(url).query)[1]['feed']: (url, item)
                 for url, item, _ in choices.rows}
        shared, folder = views['catalogue_shared']
        titles = open_url(action(folder, 'Open paged list'))
        [(detail, tile, _)] = titles.rows
        link = action(tile, 'Show containing lists')
        self.assertEqual(routes.parse(urlsplit(link).query),
                         ('trakt_catalogue_lists', routes.parse(urlsplit(detail).query)[1]))
        for private in ('Synthetic personal', 'Synthetic liked', 'synthetic-owner', 'Twin', 'trakt-list:'):
            self.assertNotIn(private, repr(tile.actions) + repr(tile.tag.values['plot']))
        before = len(self.service.requests)
        matches = open_url(link)
        self.assertEqual(len(self.service.requests) - before, 5)
        self.assertEqual([item.label for _, item, _ in matches.rows],
                         ['1. Personal — Synthetic personal a', '2. Liked — Synthetic liked a'])
        self.assertEqual(matches.details, [])
        for url, item, is_folder in matches.rows:
            self.assertTrue(is_folder)
            self.assertEqual(routes.parse(urlsplit(url).query)[0], 'trakt_list')
            self.assertNotIn('Synthetic', url + repr(item.actions))
            direct = open_url(url)
            paged = open_url(action(item, 'Open paged list'))
            self.assertEqual([entry[0] for entry in direct.rows], [entry[0] for entry in paged.rows])
            self.assertEqual(action(item, 'Return to catalogue'), shared)
        single = views['catalogue_single'][0]
        self.assertEqual(len(open_url(single).rows), 2)
        personal.pop()
        success, stale = self.invoke('?' + urlsplit(link).query)
        self.assertFalse(success)
        self.assertEqual(stale.rows, [])
        self.assertEqual(len(open_url(single).rows), 3)
        self.assert_catalogue_reads(start)

    def test_catalogue_shared_title_and_representative_links_recheck_distinct_memberships(self):
        personal = self.catalogue_fixture()
        start = len(self.service.requests)
        success, root = self.invoke()
        self.assertTrue(success)
        shortcut, = [url for url, item, folder in root.rows if folder and item.label == 'Titles across selected lists']
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(url for url, item, folder in menu.rows if folder and item.label == 'Titles across selected lists')
        self.assertEqual(shortcut, source)
        self.assertEqual(len(self.service.requests), start)
        self.assertEqual(routes.parse(urlsplit(source).query), ('trakt_catalogue_sources', {}))
        success, choices = self.invoke('?' + urlsplit(shortcut).query)
        self.assertTrue(success)
        self.assertEqual([item.label for _, item, _ in choices.rows],
                         ['All', 'Movies', 'Shows', 'Shared (in 2 or more lists)',
                          'Released — newest first', 'Upcoming — soonest first', 'Next 30 days', 'Date unknown',
                          'Only in one list', 'Released movies — newest first', 'Premiered shows — newest first',
                          'Upcoming movies — soonest first', 'Upcoming show premieres — soonest first'])
        views = {}
        for target, item, folder in choices.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_catalogue')
            self.assertEqual(set(params), {'feed', 'ref'})
            self.assertRegex(params['ref'], r'^[0-9a-f]{64}$')
            command = dict(item.actions)['Open paged list']
            page = command[len('Container.Update('):-1]
            self.assertEqual(routes.parse(urlsplit(page).query), ('trakt_catalogue_page', dict(params, page=1)))
            views[params['feed']] = '?' + urlsplit(target).query
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', '/users/settings', None)])
        success, titles = self.invoke(views['catalogue_all'])
        self.assertTrue(success)
        self.assertEqual([(item.tag.values['type'], item.tag.values['ids'][0]['trakt'])
                          for _, item, _ in titles.rows], [('movie', '31'), ('movie', '20'), ('tvshow', '20')])
        all_detail = titles.rows[-1][0]
        success, shared = self.invoke(views['catalogue_shared'])
        self.assertTrue(success)
        [(shared_detail, _, folder)] = shared.rows
        self.assertFalse(folder)
        self.assertEqual(routes.parse(urlsplit(shared_detail).query)[0], 'trakt_catalogue_details')
        success, info = self.invoke('?' + urlsplit(shared_detail).query)
        self.assertTrue(success)
        self.assertIn('Selected lists: 2', info.details[-1][1])
        self.assert_catalogue_reads(start)
        seasons = self.discovery_action(titles, 'show', 'Browse seasons (reads Trakt history)')
        self.assertTrue(self.invoke('?' + urlsplit(seasons).query)[0])

        # The second list still contains the show. Old source links must not switch lists.
        personal.pop()
        self.assertFalse(self.invoke('?' + urlsplit(seasons).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(shared_detail).query)[0])
        success, info = self.invoke('?' + urlsplit(all_detail).query)
        self.assertTrue(success)
        self.assertIn('Selected lists: 1', info.details[-1][1])
        success, refreshed = self.invoke(views['catalogue_all'])
        self.assertTrue(success)
        fresh = self.discovery_action(refreshed, 'show', 'Browse seasons (reads Trakt history)')
        self.assertNotEqual(seasons, fresh)
        self.assertTrue(self.invoke('?' + urlsplit(fresh).query)[0])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_catalogue_date_folders_and_saved_details_roll_forward_without_history(self, clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-01'
        personal[1]['show']['first_aired'] = '2026-01-31T01:00:00+01:00'
        start = len(self.service.requests)
        success, choices = self.invoke('?route=trakt_catalogue_sources')
        self.assertTrue(success)
        targets = {routes.parse(urlsplit(url).query)[1]['feed']: url for url, _, _ in choices.rows}
        for feed, label in [('released', 'Movie release 2026-01-01 UTC — Twin + Moon'),
                            ('undated', 'Movie release date unknown — Another movie'),
                            ('upcoming', 'Show premiere 2026-01-31 UTC — Twin + Moon'),
                            ('next_30', 'Show premiere 2026-01-31 UTC — Twin + Moon'),
                            ('released_movies', 'Movie release 2026-01-01 UTC — Twin + Moon'),
                            ('upcoming_shows', 'Show premiere 2026-01-31 UTC — Twin + Moon')]:
            success, screen = self.invoke('?' + urlsplit(targets['catalogue_' + feed]).query)
            self.assertTrue(success)
            [(detail, item, folder)] = screen.rows
            self.assertEqual(item.label, label)
            self.assertFalse(folder)
            self.assertNotIn('Twin', detail)
            success, info = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertEqual(info.details[-1][0], label)
        self.assertIn('Selected lists: 2', info.details[-1][1])
        clock.return_value = datetime(2026, 1, 31, tzinfo=timezone.utc)
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, released = self.invoke('?' + urlsplit(targets['catalogue_released']).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['type'] for _, item, _ in released.rows], ['tvshow', 'movie'])
        for feed, expected in [('released_shows', ['tvshow']), ('upcoming_movies', []), ('upcoming_shows', [])]:
            success, screen = self.invoke('?' + urlsplit(targets['catalogue_' + feed]).query)
            self.assertTrue(success)
            self.assertEqual([item.tag.values['type'] for _, item, _ in screen.rows], expected)
        self.assert_catalogue_reads(start)

    def test_catalogue_requires_later_provider_pages_even_for_first_page_and_early_match(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])
        start = len(self.service.requests)
        success, choices = self.invoke('?route=trakt_catalogue_sources')
        self.assertTrue(success)
        command = dict(choices.rows[0][1].actions)['Open paged list']
        query = '?' + urlsplit(command[len('Container.Update('):-1]).query
        self.service.fail_later_page = True
        success, failed = self.invoke(query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        success, search = self.invoke('?action=search_catalogue', search_text='synthetic 000')
        self.assertFalse(success)
        self.assertFalse(any(event[0] == 'search_select' for event in search.events))
        self.assertNotIn('Paged synthetic 000', str(search.details))
        self.service.fail_later_page = False
        success, recovered = self.invoke(query)
        self.assertTrue(success)
        self.assertEqual(len(recovered.rows), 21)
        self.assertEqual(recovered.rows[-1][1].label, 'Next page')
        self.assert_catalogue_reads(start)

    def test_explicit_movie_show_search_uses_literal_authenticated_get_without_directory_or_history(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        text = '  Synthetic + (Title): /?  '
        literal = r'Synthetic \+ \(Title\)\: \/\?'
        def response(host, method, path):
            endpoint = urlsplit(path).path
            if endpoint.startswith('/search/'):
                kind = endpoint.rsplit('/', 1)[-1]
                self.assertEqual(method, 'GET')
                self.assertEqual(parse_qs(urlsplit(path).query),
                    {'query': [literal], 'fields': ['title'], 'page': ['1'], 'limit': ['100']})
                return 200, [{'type': kind, kind: {'ids': {'trakt': 31},
                    'title': 'Search match', 'year': 2020}}]
            return None
        self.service.hook = response
        for action, kind in (('search_movies', 'movie'), ('search_shows', 'show')):
            with self.subTest(kind=kind):
                before = len(self.service.requests)
                success, screen = self.invoke('?action=' + action, search_text=text, search_answers=[0, -1])
                self.assertTrue(success)
                requests = self.service.requests[before:]
                self.assertTrue(any(urlsplit(path).path == '/search/' + kind for _, _, path, _ in requests))
                self.assertTrue(all(host == 'api.trakt.tv' and method == 'GET' for host, method, _, _ in requests))
                self.assertTrue(all(urlsplit(path).path in {'/users/settings', '/search/' + kind}
                                    for _, _, path, _ in requests))
                self.assertEqual(screen.ends, [])
                self.assertEqual(screen.rows, [])
                self.assertEqual(len(screen.details), 1)
                selectors = [event for event in screen.events if event[0] == 'search_select']
                self.assertEqual(len(selectors), 2)
                self.assertEqual(selectors[-1][-1], 0)
                self.assertIn('Search match', str(screen.details))
                self.assertNotIn(text.strip(), str(screen.events) + str(screen.details))
                self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(text.strip().encode(), path.read_bytes())
        self.assertEqual((self.program / 'sentinel').read_bytes(), b'synthetic unrelated profile')

    def test_search_account_change_during_result_selection_hides_stale_metadata(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.service.hook = lambda host, method, path: (200, [{'type': 'movie',
            'movie': {'ids': {'trakt': 31}, 'title': 'Stale private result'}}]) if path.startswith('/search/movie?') else None
        def disconnect(screen):
            self.assertTrue(self.invoke('?action=disconnect')[0])
        success, screen = self.invoke('?action=search_movies', search_text='Synthetic title',
                                      search_answers=[0], on_search_select=disconnect)
        self.assertFalse(success)
        self.assertEqual(screen.ends, [])
        self.assertEqual(screen.rows, [])
        self.assertEqual(len(screen.details), 1)
        self.assertNotIn('Stale private result', str(screen.details))
        self.assertIn('changed', screen.details[0][1])

    def test_widget_setup_and_local_info_work_without_configuration_or_account_io(self):
        (self.install / 'resources/development.json').unlink()
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        self.assertEqual(len(menu.rows), 10)
        self.assertTrue(all(folder for _, _, folder in menu.rows))
        self.assertEqual(menu.details, [])
        success, info = self.invoke('?action=device_info', local_info=lambda: 'Local synthetic build information')
        self.assertTrue(success)
        self.assertEqual(info.details[-1][1], 'Local synthetic build information')
        self.assertEqual(self.paths, [])
        self.assertEqual(self.factories, [])
        self.assertEqual(self.service.requests, [])
        self.assertFalse(self.profile.exists())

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

    def test_widget_help_symptoms_keep_focus_in_both_menus_without_account_access(self):
        choices = [3, 0, 2, 4, 1]
        success, screen = self.local_widget_help(
            symptom_menus=(1, 2, 3, 4, 5, 6, 8), search_answers=[4, *choices, -1, 4, -1, -1])
        self.assertTrue(success)
        self.assertEqual([event[-1] for event in screen.events], [0, 0, *choices, 4, 1, 4])
        self.assertEqual([title for title, _ in screen.details],
                         ['Widget setup — ' + WIDGET_SYMPTOMS[i] for i in choices])
        guidance = [('Check saved lists (reads Trakt list names)',), ('Local Trakt wait',),
                    ('Device / build information (no network)',), ('Next', 'Continue'), ('Back', 'focus')]
        for index, (_, body) in zip(choices, screen.details, strict=True):
            for phrase in guidance[index]:
                self.assertIn(phrase, body)
        self.assertNotRegex(str(screen.details), r'synthetic|plugin://|https?://|special://')

    def test_widget_help_invalid_symptom_stops_without_opening_a_viewer_or_returning_to_parent(self):
        for answer in (-2, len(WIDGET_SYMPTOMS), True, False, None, 1.0, -1.0, 'synthetic-private'):
            with self.subTest(answer=answer):
                success, screen = self.local_widget_help(symptom_menus=(1,), search_answers=[4, answer, -1])
                self.assertFalse(success)
                self.assertEqual(len(screen.events), 2)
                self.assertEqual(screen.details, [])

    def test_widget_help_abort_in_symptom_picker_or_viewer_stops_both_menus(self):
        def stop_in_picker(screen):
            if len(screen.events) == 2:
                screen.abort = True

        def stop_in_viewer(screen):
            viewer = screen.textviewer
            def show(title, body):
                viewer(title, body)
                screen.abort = True
            screen.textviewer = show

        for setup, select, viewers in ((None, stop_in_picker, 0), (stop_in_viewer, None, 1)):
            with self.subTest(viewers=viewers):
                success, screen = self.local_widget_help(
                    symptom_menus=(1,), search_answers=[4, 0, -1, -1],
                    setup_screen=setup, on_search_select=select)
                self.assertFalse(success)
                self.assertEqual((len(screen.events), len(screen.details)), (2, viewers))

    def test_widget_help_returns_to_the_last_topic_then_back_exits_locally(self):
        seen = []
        choices = [2, 0, 3, 1]
        success, screen = self.local_widget_help(search_answers=choices + [-1],
            on_search_select=lambda dialog: seen.append(len(dialog.details)))
        self.assertTrue(success)
        self.assertEqual(seen, [0, 1, 2, 3, 4])
        self.assertEqual([event[-1] for event in screen.events], [0] + choices)
        self.assertEqual([title for title, _ in screen.details],
                         ['Widget setup — ' + WIDGET_TOPICS[i] for i in choices])
        self.assertNotRegex(str(screen.details), r'synthetic|plugin://|https?://|special://')

    def test_widget_help_back_and_invalid_topic_indexes_do_not_open_a_viewer(self):
        for answer in (-1, -2, len(WIDGET_TOPICS), True, False, None, 1.0, -1.0, 'synthetic-private'):
            with self.subTest(answer=answer):
                success, screen = self.local_widget_help(search_answers=[answer, -1])
                self.assertEqual(success, type(answer) is int and answer == -1)
                self.assertEqual(len(screen.events), 1)
                self.assertEqual(screen.details, [])

    def test_widget_help_abort_suppresses_every_subsequent_dialog(self):
        def abort(screen):
            screen.abort = True

        def stop_in_viewer(screen):
            viewer = screen.textviewer
            def show(title, body):
                viewer(title, body)
                abort(screen)
            screen.textviewer = show

        for setup, select, menus, viewers in ((abort, None, 0, 0), (None, abort, 1, 0), (stop_in_viewer, None, 1, 1)):
            with self.subTest(menus=menus, viewers=viewers):
                success, screen = self.local_widget_help(setup_screen=setup, on_search_select=select,
                                                         search_answers=[0, -1])
                self.assertFalse(success)
                self.assertEqual((len(screen.events), len(screen.details)), (menus, viewers))

    def test_status_uses_fixed_guidance_even_for_an_unrecognized_local_state(self):
        for state, label, guidance in (
                ('refresh_required', 'refresh required', 'The next online read may need to refresh your login.'),
                ('synthetic-private', 'unavailable', 'Keep the row and note where the check failed.')):
            with self.subTest(label=label), patch.object(video.trakt_tokens, 'TokenStore') as store:
                store.return_value.snapshot.return_value.state = state
                success, screen = self.invoke('?action=status')
                self.assertTrue(success)
                [(_, message)] = screen.details
                self.assertIn(f'Local status: {label}. No network test was run.', message)
                self.assertIn(guidance, message)
                self.assertNotIn('synthetic', message)
                self.assertFalse(self.factories or self.service.requests)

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

    def test_local_wait_requires_consent_and_does_not_create_a_missing_limiter(self):
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            success, screen = self.invoke('?action=status', **kwargs)
            self.assertFalse(success)
            self.assertFalse(screen.details or self.paths or self.profile.exists())
        self.assert_wait('no record')
        profile = video.development_config.scoped_profile(self.profile, CONFIG)
        self.assertFalse((profile / 'limits').exists())

    def test_local_wait_uses_trakt_deadline_only_and_never_reserves_or_changes_limits(self):
        profile = video.development_config.scoped_profile(self.profile, CONFIG)
        other = service_runtime.RequestLimits(profile, 'realdebrid', clock=lambda: 1000)
        self.assertEqual(other.reserve(), 0)
        other.observe(429, {'Retry-After': '9000'})
        self.assert_wait('none active')
        trakt = service_runtime.RequestLimits(profile, 'trakt', clock=lambda: 1000)
        trakt.observe(429, {'Retry-After': '3601'})
        path = profile / 'limits/requests.sqlite3'
        original = path.read_bytes()
        for now, expected in ((999, 'unavailable'), (1000, 'more than one hour'),
                              (1001, '3600 seconds remaining'), (4559.75, '42 seconds remaining'),
                              (4600.75, '1 second remaining'), (4601, 'none active')):
            with self.subTest(now=now):
                self.assert_wait(expected, now)
                self.assertTrue(original == path.read_bytes())
        self.assertEqual(trakt.reserve(), 3600)

    def test_local_wait_busy_sidecar_or_damaged_store_never_claims_clearance(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        path = self.factories[-1] / 'limits/requests.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            db.execute('BEGIN EXCLUSIVE')
            self.assert_wait('unavailable', self.service.wall())
            db.rollback()
        for suffix in ('-journal', '-wal', '-shm'):
            sidecar = path.with_name(path.name + suffix)
            sidecar.write_bytes(b'synthetic-private')
            self.assert_wait('unavailable', self.service.wall())
            self.assertEqual(sidecar.read_bytes(), b'synthetic-private')
            sidecar.unlink()
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE state SET cooldown=-1 WHERE provider='trakt'")
            db.commit()
        self.assert_wait('unavailable', self.service.wall())
        path.write_bytes(b'synthetic-private')
        self.assert_wait('unavailable', self.service.wall())
        self.assertEqual(path.read_bytes(), b'synthetic-private')

    def test_local_wait_leaves_wal_database_without_sidecars_untouched(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        path = self.factories[-1] / 'limits/requests.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone(), ('wal',))
        self.assertEqual(list(path.parent.iterdir()), [path])
        original = path.read_bytes()
        # Detect even a transient sidecar created and removed during the read.
        os.utime(path.parent, (1000, 1000))
        stamp = path.parent.stat().st_mtime_ns
        self.assert_wait('unavailable', self.service.wall())
        self.assertEqual(path.parent.stat().st_mtime_ns, stamp)
        self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertTrue(original == path.read_bytes())

    def test_local_status_rejects_unsafe_database_or_sidecar_before_access(self):
        profile = video.development_config.scoped_profile(self.profile, CONFIG)
        directory = profile / 'limits'
        directory.mkdir(parents=True)
        target = self.root / 'synthetic-private'
        target.write_bytes(b'untouched')
        for suffix in ('', '-journal', '-wal', '-shm'):
            link = directory / ('requests.sqlite3' + suffix)
            link.symlink_to(target)
            success, screen = self.invoke('?action=status')
            self.assertFalse(success)
            self.assertFalse(screen.details or self.factories or self.service.requests)
            self.assertEqual(target.read_bytes(), b'untouched')
            link.unlink()

    def test_widget_picker_reaches_saved_show_terminal_and_reopens_after_restart(self):
        self.invoke('?action=connect')
        self.invoke('?action=choose')
        start = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        self.assertEqual(len(self.service.requests), start)
        show_source = next(target for target, _, _ in menu.rows if 'route=trakt_show_sources' in target)
        success, lists = self.invoke('?' + urlsplit(show_source).query)
        self.assertTrue(success)
        success, shows = self.invoke('?' + urlsplit(lists.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(shows.rows), 1)
        success, views = self.invoke('?' + urlsplit(shows.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(views.rows), 5)
        self.assertFalse(any('/progress/' in row[2] or '/sync/playback' in row[2]
                             for row in self.service.requests[start:]))
        target = next(target for target, _, _ in views.rows if 'route=trakt_show_unwatched' in target)
        # Every invoke constructs a new runtime from the same persisted selection.
        for _ in range(2):
            success, episodes = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            self.assertEqual(len(episodes.rows), 1)
            self.assertEqual(episodes.rows[0][1].tag.values['episode'], 1)
            self.assertFalse(any(event[0] in {'confirm', 'open'} for event in episodes.events))
        progress = {routes.parse(urlsplit(url).query)[1]['view']: url
                    for url, _, _ in views.rows if 'route=trakt_show_progress' in url}
        self.assertEqual(set(progress), {'continue', 'next', 'upcoming'})
        for view, url in progress.items():
            for _ in range(2):
                success, rows = self.invoke('?' + urlsplit(url).query)
                self.assertTrue(success)
                self.assertEqual(len(rows.rows), 1 if view == 'next' else 0)
                if rows.rows:
                    self.assertEqual(rows.rows[0][1].tag.values['episode'], 1)
                    self.assertIn('route=trakt_episode_details', rows.rows[0][0])
                self.assertFalse(any(event[0] in {'confirm', 'open'} for event in rows.events))
        self.assertTrue(all(row[1] == 'GET' for row in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        for stale_target in [target, *progress.values()]:
            success, stale = self.invoke('?' + urlsplit(stale_target).query)
            self.assertFalse(success)
            self.assertEqual(stale.rows, [])

    def test_abort_during_local_confirmation_does_not_open_storage(self):
        for action in ('probe', 'status'):
            self.assertFalse(self.invoke('?action=' + action, abort_on_consent=True)[0])
        self.assertEqual(self.paths, [])
        self.assertEqual(self.factories, [])
        self.assertFalse(self.profile.exists())

    def choose_with_warning(self, answer, *, confirm=True, during_confirmation=None, abort=False):
        def setup(screen):
            screen.answer = answer
            ask = screen.yesno

            def yesno(*args):
                # The first confirmation consents only to loading the choices.
                if any(event[0] == 'select' for event in screen.events):
                    if during_confirmation is not None:
                        during_confirmation()
                    screen.confirm = confirm
                    screen.abort = abort
                return ask(*args)

            screen.yesno = yesno

        start = len(self.service.requests)
        success, screen = self.invoke('?action=choose', setup_screen=setup)
        self.assertTrue(success)
        if during_confirmation is None:
            self.assertEqual([(method, urlsplit(path).path) for _, method, path, _ in self.service.requests[start:]],
                             [('GET', '/users/settings'), ('GET', '/users/me/lists'), ('GET', '/users/likes/lists')])
        consent, *prompts = [event[2] for event in screen.events if event[0] == 'confirm']
        self.assertIn('Read your personal and liked Trakt lists', consent)
        self.assertNotRegex(str((prompts, screen.details)).lower(), r'synthetic|trakt-list|plugin://|[a-f0-9]{64}')
        return prompts, screen.details[-1][1]

    def test_duplicate_choice_labels_show_saved_order_without_renaming_titles(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        start = len(self.service.requests)
        name = '[B]Synthetic pair[/B]'
        display = '(B)Synthetic pair(/B)'

        def duplicates(host, method, path):
            if path.startswith('/users/me/lists?'):
                # A provider name can itself imitate a saved position.
                return 200, [{'ids': {'trakt': 1}, 'name': name}, {'ids': {'trakt': 3}, 'name': 'List 2 — ' + name}]
            if path.startswith('/users/likes/lists?'):
                return 200, [{'list': {'ids': {'trakt': 2}, 'name': name,
                                       'user': {'ids': {'slug': 'synthetic-owner'}}}}]

        self.service.hook = duplicates
        pickers = []
        select = VideoScreen.multiselect

        def capture(screen, title, labels, preselect):
            pickers.append((list(labels), list(preselect)))
            return select(screen, title, labels, preselect)

        with patch.object(VideoScreen, 'multiselect', capture):
            self.assertFalse(self.choose_with_warning([2, 0])[0])
            self.assertFalse(self.choose_with_warning(None)[0])
            prompts, _ = self.choose_with_warning([], confirm=False)
            self.assertEqual(len(prompts), 1)
        misleading = 'Personal — List 2 — ' + display
        unsaved = ['Personal — ' + display, misleading, 'Liked — ' + display]
        saved = ['List 2 — Personal — ' + display, misleading, 'List 1 — Liked — ' + display]
        self.assertEqual(pickers, [(unsaved, []), (saved, [0, 2]), (saved, [0, 2])])
        _, sources = self.invoke('?route=trakt_sources')
        self.assertEqual([item.label for _, item, _ in sources.rows],
                         ['List 1 — ' + display, 'List 2 — ' + display])
        for (url, _, _), owner in zip(sources.rows, ('synthetic-owner/lists/2', 'me/lists/1'), strict=True):
            self.assertNotRegex(url, r'Synthetic|Personal|Liked|List')
            ok, titles = self.invoke('?' + urlsplit(url).query)
            self.assertTrue(ok)
            self.assertEqual([item.label for _, item, _ in titles.rows], ['Synthetic movie', 'Synthetic show'])
            self.assertEqual(urlsplit(self.service.requests[-1][2]).path, '/users/' + owner + '/items')
        self.assertTrue(all(method == 'GET' and body is None for _, method, _, body in self.service.requests[start:]))

    def test_source_pickers_number_display_collisions_and_keep_urls_across_reorder_and_rename(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        names = ['[B]Straße films', 'Independent', 'Watch later']

        def lists(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': name} for i, name in enumerate(names, 1)]
            if path.startswith('/users/likes/lists?'):
                return 200, []

        def folders(route, labels):
            start = len(self.service.requests)
            ok, screen = self.invoke('?route=' + route)
            self.assertTrue(ok)
            self.assertFalse(screen.details)
            self.assertEqual([item.label for _, item, _ in screen.rows], labels)
            self.assertTrue(all(folder for _, _, folder in screen.rows))
            urls = [url for url, _, _ in screen.rows]
            self.assertEqual(len(set(urls)), 3)
            self.assertNotRegex(repr(urls), r'films|Independent|Watch|List|trakt-list')
            self.assert_catalogue_reads(start)
            self.assertEqual([urlsplit(r[2]).path for r in self.service.requests[start:]],
                             ['/users/settings', '/users/me/lists', '/users/likes/lists'])
            return urls

        self.service.hook = lists
        self.choose_with_warning([0, 1, 2])
        routes = ('trakt_sources', 'trakt_browse_sources', 'trakt_movie_sources', 'trakt_show_sources')
        unique = ['(B)Straße films', 'Independent', 'Watch later']
        saved = {route: folders(route, unique) for route in routes}

        # Different names on Trakt, indistinguishable after Kodi escaping, folding and spacing.
        names[2] = '(b)STRASSE  films'
        self.choose_with_warning([2, 0, 1])
        for route in routes:
            with self.subTest(route=route):
                expected = ['List 1 — (b)STRASSE  films', 'List 2 — (B)Straße films', 'List 3 — Independent']
                self.assertEqual(folders(route, expected), [saved[route][i] for i in (2, 0, 1)])
        names[2] = 'Watch later'
        for route in routes:
            self.assertEqual(folders(route, [unique[i] for i in (2, 0, 1)]),
                             [saved[route][i] for i in (2, 0, 1)])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Independent', path.read_bytes())

    def test_check_lists_requires_explicit_consent_before_storage_or_network(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        [(target, folder)] = [(url, folder) for url, item, folder in menu.rows
                              if item.label == 'Check saved lists (reads Trakt list names)']
        self.assertEqual((target, folder), ('plugin://' + video.ADDON_ID + '/?action=check_lists', False))
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            ok, screen = self.invoke('?action=check_lists', **kwargs)
            self.assertFalse(ok)
            [(kind, _, prompt)] = screen.events
            self.assertEqual(kind, 'confirm')
            self.assertIn('Trakt', prompt)
            self.assertIn('No titles or watch history', prompt)
            self.assertEqual((screen.details, screen.ends), ([], [(False, False)]))
        self.assertEqual((self.paths, self.factories, self.service.requests), ([], [], []))
        self.assertFalse(self.profile.exists())

    def test_check_lists_reports_saved_positions_without_saving_or_substituting_names(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': key}, 'name': 'Private collection'} for key in personal]
        self.service.hook = directory
        personal = [3601, 3602, 3603]

        def report():
            start = len(self.service.requests)
            with patch('resources.lib.trakt_preferences.AccountPreferences.save') as save:
                ok, screen = self.invoke('?action=check_lists')
                save.assert_not_called()
            self.assertTrue(ok)
            self.assert_search_list_reads(start)
            self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
            self.assertFalse(any(event[0] in {'select', 'search_select'} for event in screen.events))
            self.assertNotRegex(repr((screen.details, screen.events)).lower(),
                                r'private collection|synthetic|360[1-4]|trakt-list|plugin://|[a-f0-9]{64}')
            self.assertNotIn(str(self.profile), repr(screen.details))
            [(_, message)] = screen.details
            return message

        self.assertIn('No saved lists. Use Choose personal or liked lists first.', report())
        self.choose_with_warning([2, 3, 0])
        saved = [url for url, _, _ in self.invoke('?route=trakt_sources')[1].rows]
        self.assertEqual(len(saved), 3)
        all_found = report()
        self.assertIn('Saved lists: 3\nFound: 3\nPersonal: 2\nLiked: 1', all_found)
        self.assertIn('All saved lists found', all_found)
        # The two missing personal lists share names with both a new and an unselected list.
        personal = [3602, 3604]
        missing = report()
        self.assertIn('Saved lists: 3\nFound: 1\nPersonal: 0\nLiked: 1', missing)
        self.assertIn('Missing saved positions: 1, 3', missing)
        self.assertIn('Keep your choices', missing)
        personal = [3603, 3602, 3601]
        self.assertEqual(report(), all_found)
        self.assertEqual([url for url, _, _ in self.invoke('?route=trakt_sources')[1].rows], saved)

    def test_check_lists_suppresses_counts_after_selection_change_or_disconnect(self):
        self.catalogue_fixture()
        for change in ('?action=choose', '?action=disconnect'):
            def configure(screen):
                screen.on_close = lambda: self.invoke(change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))
            ok, screen = self.invoke('?action=check_lists', setup_screen=configure)
            self.assertFalse(ok)
            self.assertEqual(screen.events.count(('close',)), 1)
            [(_, message)] = screen.details
            self.assertIn('changed', message)
            self.assertNotIn('Saved lists:', message)

    def test_check_lists_cancel_and_index_failure_never_report_partial_counts(self):
        self.catalogue_fixture()
        for cancel in (True, False):
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=check_lists', setup_screen=self.interrupted_list_index(cancel))
            self.assertFalse(ok)
            self.assert_search_list_reads(start)
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertEqual(bool(screen.details), not cancel)
            self.assertNotRegex(repr(screen.details), r'private upstream|Synthetic|Saved lists:|Missing saved')

    def test_missing_list_cancellation_preserves_saved_widget_until_explicit_replacement(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        prompts, message = self.choose_with_warning([0, 1])
        self.assertFalse(prompts)
        self.assertIn('choices saved', message)
        _, sources = self.invoke('?route=trakt_sources')
        personal, liked = ['?' + urlsplit(url).query for url, _, _ in sources.rows]

        def missing(host, method, path):
            if path.startswith('/users/likes/lists?'):
                return 200, []

        original = self.service.hook
        for confirm in (False, 1, True):
            self.service.hook = missing
            prompts, message = self.choose_with_warning([0], confirm=confirm)
            [prompt] = prompts
            self.assertIn('Replace saved list choices?', prompt)
            self.assertIn('Previously saved: 2. Missing from this lookup: 1. New selection: 1.', prompt)
            self.assertIn('choices saved' if confirm is True else 'Cancelled', message)
            self.service.hook = original
            self.assertTrue(self.invoke(personal)[0])
            self.assertEqual(self.invoke(liked)[0], confirm is not True)

    def test_clear_needs_confirmation_but_cancel_and_normal_edit_do_not_prompt(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertFalse(self.choose_with_warning([0, 1])[0])
        self.assertFalse(self.choose_with_warning([1])[0])
        self.assertFalse(self.choose_with_warning(None)[0])
        _, sources = self.invoke('?route=trakt_sources')
        [(target, _, _)] = sources.rows
        query = '?' + urlsplit(target).query
        for confirm, abort in ((False, False), (True, True), (True, False)):
            prompts, message = self.choose_with_warning([], confirm=confirm, abort=abort)
            [prompt] = prompts
            self.assertIn('Clear all saved list choices?', prompt)
            self.assertIn('Previously saved: 1. Missing from this lookup: 0. New selection: 0.', prompt)
            saved = confirm and not abort
            self.assertIn('choices saved' if saved else 'Cancelled', message)
            self.assertEqual(self.invoke(query)[0], not saved)

    def test_clear_cannot_overwrite_a_newer_choice_or_cross_account_replacement(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.choose_with_warning([0, 1])
        _, sources = self.invoke('?route=trakt_sources')
        personal, liked = ['?' + urlsplit(url).query for url, _, _ in sources.rows]

        def switch_account():
            self.invoke('?action=disconnect')
            self.service.account = 'b'
            self.invoke('?action=connect')
            self.choose_with_warning([0])

        for change in (lambda: self.choose_with_warning([1]), switch_account):
            prompts, message = self.choose_with_warning([], during_confirmation=change)
            self.assertEqual(len(prompts), 1)
            self.assertIn('changed', message)
            if change is switch_account:
                self.assertFalse(self.invoke(liked)[0])
                _, updated = self.invoke('?route=trakt_sources')
                [(url, _, _)] = updated.rows
                self.assertNotEqual('?' + urlsplit(url).query, personal)
            else:
                self.assertFalse(self.invoke(personal)[0])
                self.assertTrue(self.invoke(liked)[0])

    def test_real_factory_login_choice_widget_restart_and_disconnect(self):
        _, screen = self.invoke('?action=connect')
        self.assertIn('Connection: authorized.', screen.details[-1][1])
        self.assertTrue(self.invoke('?action=choose')[0])
        success, sources = self.invoke('?route=trakt_sources')
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 2)
        source = sources.rows[0][0]
        self.assertTrue(source.startswith('plugin://' + video.ADDON_ID + '/'))
        success, listing = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        self.assertTrue(listing.rows)
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in listing.events))
        for target, item, _ in listing.rows:
            self.assertTrue(target.startswith('plugin://' + video.ADDON_ID + '/'))
            self.assertTrue(item.art)
            self.assertTrue(all('plugin://plugin.video.homefx/?' not in command for _, command in item.actions))
        # Open show seasons and episodes through actual candidate-generated URLs.
        show = next(row[0] for row in listing.rows if 'trakt_seasons' in row[0])
        success, seasons = self.invoke('?' + urlsplit(show).query)
        self.assertTrue(success)
        self.assertTrue(seasons.rows)
        success, episodes = self.invoke('?' + urlsplit(seasons.rows[0][0]).query)
        self.assertTrue(success)
        self.assertTrue(episodes.rows)
        before = len(self.service.requests)
        _, disconnected = self.invoke('?action=disconnect')
        self.assertIn('Connection: disconnected.', disconnected.details[-1][1])
        self.assertEqual(len(self.service.requests), before)
        self.assertFalse(self.invoke('?' + urlsplit(source).query)[0])
        self.assertEqual(len(self.service.requests), before)
        self.assertEqual((self.program / 'sentinel').read_bytes(), b'synthetic unrelated profile')
        self.assertEqual(routes.url('trakt_sources'), 'plugin://plugin.video.homefx/?route=trakt_sources')

    def continue_fixture(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        original = self.service.respond
        episode = {'ids': {'trakt': 201}, 'season': 1, 'number': 1, 'title': 'Synthetic episode',
                   'first_aired': '2019-01-01T00:00:00Z'}
        paused = [{'type': 'episode', 'show': {'ids': {'trakt': 20}}, 'episode': episode,
                   'paused_at': '2020-02-01T00:00:00Z', 'progress': 35},
                  {'type': 'movie', 'movie': {'ids': {'trakt': 201}},
                   'paused_at': '2020-01-01T00:00:00Z', 'progress': 50}]
        def respond(host, method, path, body, headers):
            if path.startswith('/sync/playback?'):
                return 200, paused
            if path == '/users/me/watched/movies':
                return 200, []
            if path == '/movies/201?extended=full':
                return 200, {'ids': {'trakt': 201}, 'title': 'Synthetic movie', 'released': '2019-01-01'}
            if path.startswith('/shows/20/progress/watched?'):
                return 200, {'seasons': []}
            if path == '/shows/20/seasons?extended=full':
                return 200, [{'number': 1, 'ids': {'trakt': 100}, 'episode_count': 1}]
            if path == '/shows/20/seasons/1?extended=full':
                return 200, [episode]
            if path == '/shows/20/seasons/1/episodes/1?extended=full':
                return 200, episode
            return original(host, method, path, body, headers)
        self.service.respond = respond
        return paused

    def test_find_continue_requires_scope_and_valid_input_before_access(self):
        (self.install / 'resources/development.json').unlink()
        _, picker = self.invoke('?route=trakt_widget_menu')
        self.assertFalse(any('find_continue' in url for url, _, _ in picker.rows))
        for answer, text in ((-1, 'private'), (False, 'private'), (3, 'private'),
                             (0, ''), (1, '   '), (2, 'x' * 129), (0, 'private\x00query')):
            with self.subTest(answer=answer, text=text):
                ok, screen = self.invoke('?action=find_continue', search_answers=[answer], search_text=text)
                self.assertFalse(ok)
                scope = screen.events[0]
                self.assertIn('account-wide Trakt history', scope[1])
                self.assertEqual(scope[2], ('Movies and episodes', 'Movies only', 'Episodes only'))
                expected = ['search_select']
                if type(answer) is int and 0 <= answer < 3:
                    expected.append('input')
                    self.assertIn('local', screen.events[1][1])
                self.assertEqual([event[0] for event in screen.events], expected)
                self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], []))
                if answer == -1 or not text.strip():
                    self.assertEqual(screen.details, [])
        self.assertEqual((self.paths, self.factories, self.service.requests), ([], [], []))
        self.assertFalse(self.profile.exists())

    def assert_continue_reads(self, start, scope):
        paths = ['/users/settings', '/sync/playback?page=1&limit=100']
        if scope != 2:
            paths.append('/users/me/watched/movies')
        if scope != 1:
            paths.extend(['/shows/20/progress/watched?hidden=false&specials=false',
                          '/shows/20/seasons/1/episodes/1?extended=full'])
        if scope != 2:
            paths.append('/movies/201?extended=full')
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', path, None) for path in paths])

    def test_find_continue_scopes_preserve_latest_order_progress_and_back_focus(self):
        paused = self.continue_fixture()
        # Same numeric ID in the two namespaces, with the newer pause returned last.
        paused[1]['paused_at'] = '2020-02-29T22:15:00-03:00'
        movie, episode = 'Movie — Synthetic movie', 'Episode — S1E1 — Synthetic episode'
        for scope, labels in enumerate(((movie, episode), (movie,), (episode,))):
            with self.subTest(scope=scope):
                start = len(self.service.requests)
                select = len(labels) - 1
                ok, screen = self.invoke('?action=find_continue', search_text='   sYnThEtIC ',
                                         search_answers=[scope, select, -1])
                self.assertTrue(ok)
                self.assert_continue_reads(start, scope)
                self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], []))
                _, before, after = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(before[2], labels)
                self.assertEqual(after[2:], (labels, select))
                [(_, detail)] = screen.details
                self.assertIn(labels[select], detail)
                if labels[select] == episode:
                    self.assertIn('Watch status: unknown', detail)
                    self.assertIn('Unfinished progress: 35%.', detail)
                else:
                    self.assertIn('Watch status: unwatched', detail)
                    self.assertIn('Unfinished progress: 50%.', detail)
                    self.assertIn('Last paused: 2020-03-01 01:15 UTC', detail)
                self.assertIn('Metadata only', detail)
                self.assertNotRegex(repr((screen.events, screen.details)), r'sYnThEtIC|plugin://|synthetic-access')

    def test_find_continue_excludes_watched_movie_without_hiding_same_id_episode(self):
        self.continue_fixture()
        self.service.hook = lambda host, method, path: (
            (200, [{'movie': {'ids': {'trakt': 201}}, 'plays': 1}]) if path == '/users/me/watched/movies' else None)
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=find_continue', search_text='synthetic', search_answers=[0, -1])
        self.assertTrue(ok)
        self.assert_continue_reads(start, 0)
        _, results = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(results[2], ('Episode — S1E1 — Synthetic episode',))
        self.assertEqual(screen.details, [])

    def test_find_continue_literal_escaped_private_match_and_empty_states(self):
        paused = self.continue_fixture()
        paused[0]['episode']['title'] = '[B]Straße+Moon'
        paused[0]['progress'] = 99.99
        query = 'STRASSE+Mo'
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=find_continue', search_text=query, search_answers=[0, 0, -1])
        self.assertTrue(ok)
        self.assert_continue_reads(start, 0)
        results = [event[2] for event in screen.events if event[0] == 'search_select']
        self.assertEqual(results[1], ('Episode — S1E1 — (B)Straße+Moon',))
        self.assertIn('Unfinished progress: 99.99%.', screen.details[0][1])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.lower().encode(), path.read_bytes().lower())
        for message in ('No matching titles', 'No eligible pauses'):
            ok, screen = self.invoke('?action=find_continue', search_text='Private absent title', search_answers=[0])
            self.assertTrue(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            self.assertIn(message, screen.details[0][1])
            self.assertNotIn('Private absent title', repr((screen.events, screen.details)))
            paused.clear()

    def test_find_continue_suppresses_stale_invalid_or_aborted_metadata(self):
        self.continue_fixture()
        for case, choice in (('invalid', True), ('range', 2), ('abort', 0), ('disconnect', 1)):
            def change(screen):
                if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                    if case == 'abort':
                        screen.abort = True
                    elif case == 'disconnect':
                        self.assertTrue(self.invoke('?action=disconnect')[0])
            ok, screen = self.invoke('?action=find_continue', search_text='synthetic',
                                     search_answers=[0, choice], on_search_select=change)
            self.assertFalse(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 2)
            self.assertNotRegex(repr(screen.details), r'Synthetic|Unfinished progress|S1E1')
            if case == 'abort':
                self.assertEqual(screen.details, [])
            if case == 'disconnect':
                self.assertIn('changed', screen.details[0][1])

    def test_find_continue_last_detail_failure_or_cancel_discards_all_matches(self):
        self.continue_fixture()
        for cancel in (True, False):
            def configure(screen):
                def interrupt(host, method, path):
                    if path == '/movies/201?extended=full':
                        if cancel:
                            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
                        else:
                            return 503, {'error': 'private upstream failure'}
                self.service.hook = interrupt
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=find_continue', search_text='synthetic',
                                     search_answers=[0], setup_screen=configure)
            self.assertFalse(ok)
            self.assert_continue_reads(start, 0)
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            self.assertEqual(bool(screen.details), not cancel)
            self.assertNotRegex(repr((screen.events, screen.details)), r'private upstream|Synthetic episode')

    def test_account_continue_split_feeds_scope_history_and_recheck_nested_links(self):
        paused = self.continue_fixture()
        start = len(self.service.requests)
        success, sources = self.invoke('?route=trakt_continue_sources')
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 3)
        self.assertTrue(all(req[2] == '/users/settings' for req in self.service.requests[start:]))
        for (target, _, folder), kind in zip(sources.rows[1:], ('movie', 'episode'), strict=True):
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_continue')
            self.assertEqual(params['feed'], 'continue_' + kind + 's')
            before = len(self.service.requests)
            success, listing = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            [(detail, item, folder)] = listing.rows
            self.assertFalse(folder)
            self.assertEqual(item.tag.values['type'], kind)
            self.assertIn('Container.Update(' + target + ')', dict(item.actions).values())
            success, info = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            expected = 'S1E1 — Synthetic episode' if kind == 'episode' else 'Synthetic movie'
            self.assertEqual(item.label, expected)
            self.assertEqual(info.details[-1][0], expected)
            paths = [req[2] for req in self.service.requests[before:]]
            self.assertEqual(sum(path.startswith('/sync/playback?') for path in paths), 2)
            if kind == 'movie':
                self.assertFalse(any(path.startswith('/shows/') for path in paths))
                self.assertEqual(len(item.actions), 1)
                continue
            self.assertFalse(any('/movies' in path for path in paths))
            command = dict(item.actions)['Browse seasons (reads Trakt history)']
            seasons = command[len('Container.Update('):-1]
            success, listing = self.invoke('?' + urlsplit(seasons).query)
            self.assertTrue(success)
            episodes = listing.rows[0][0]
            success, listing = self.invoke('?' + urlsplit(episodes).query)
            self.assertTrue(success)
            terminal, tile, _ = listing.rows[0]
            self.assertIn('Container.Update(' + target + ')', dict(tile.actions).values())
            self.assertTrue(self.invoke('?' + urlsplit(terminal).query)[0])
            paused.pop(0)
            for saved in (detail, seasons, episodes, terminal):
                success, stale = self.invoke('?' + urlsplit(saved).query)
                self.assertFalse(success)
                self.assertEqual(stale.rows, [])
                self.assertNotIn('Synthetic', str(stale.details))
        self.assertTrue(all(req[1] == 'GET' and '/lists' not in req[2] for req in self.service.requests[start:]))

    def test_account_continue_route_needs_no_saved_list_and_revalidates_details(self):
        self.invoke('?action=connect')
        original = self.service.respond
        paused = [True]
        def respond(host, method, path, body, headers):
            if path.startswith('/sync/playback?'):
                return 200, ([{'type': 'movie', 'progress': 35,
                    'paused_at': '2020-01-02T00:00:00Z',
                    'movie': {'ids': {'trakt': 10}, 'title': 'Synthetic movie'}}] if paused[0] else [])
            if path == '/users/me/watched/movies':
                return 200, []
            if path == '/movies/10?extended=full':
                return 200, {'ids': {'trakt': 10}, 'title': 'Synthetic movie', 'released': '2019-01-01'}
            return original(host, method, path, body, headers)
        self.service.respond = respond
        start = len(self.service.requests)
        success, sources = self.invoke('?route=trakt_continue_sources')
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 3)
        self.assertFalse(any('/sync/' in r[2] or '/watched/' in r[2] for r in self.service.requests[start:]))
        feed = sources.rows[0][0]
        for _ in range(2):
            success, rows = self.invoke('?' + urlsplit(feed).query)
            self.assertTrue(success)
            self.assertEqual(len(rows.rows), 1)
            self.assertEqual(rows.rows[0][1].tag.values['type'], 'movie')
        detail = rows.rows[0][0]
        self.assertIn('route=trakt_continue_details', detail)
        success, screen = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertTrue(screen.details)
        self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        self.assertEqual(sum(event[0] == 'open' for event in screen.events), 1)
        self.assertEqual(sum(event[0] == 'close' for event in screen.events), 1)
        self.assertFalse(any('/lists' in r[2] for r in self.service.requests[start:]))
        self.assertTrue(all(r[1] == 'GET' for r in self.service.requests[start:]))
        paused[0] = False
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, empty = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_calendar_days_requires_explicit_scope_before_configuration_or_profile(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        self.assertEqual([(url, item.label, folder) for url, item, folder in menu.rows if 'calendar_days' in url],
                         [('plugin://' + video.ADDON_ID + '/?action=calendar_days',
                           'Browse episode calendar by day (UTC)', False)])
        _, widgets = self.invoke('?route=trakt_widget_menu')
        self.assertFalse(any('calendar_days' in url for url, _, _ in widgets.rows))
        for answer in (-1, True, 2, -2, 0):
            ok, screen = self.invoke('?action=calendar_days', search_answers=[answer],
                on_search_select=(lambda s: setattr(s, 'abort', True)) if answer == 0 else None)
            self.assertFalse(ok)
            [(event, heading, choices, _)] = screen.events
            self.assertEqual(event, 'search_select')
            self.assertIn('Trakt', heading)
            self.assertEqual(choices, ('Personal calendar', 'Personal calendar — selected shows only (reads lists)'))
            self.assertEqual(screen.ends, [(False, False)])
        self.assertEqual((self.paths, self.factories, self.service.requests), ([], [], []))
        self.assertFalse(self.profile.exists())

    def calendar_day_fixture(self, selected=False):
        if selected:
            personal = self.catalogue_fixture()
            personal.append({'type': 'person', 'person': {'ids': {'trakt': 100}}})
        else:
            self.assertTrue(self.invoke('?action=connect')[0])
        clock = patch('resources.lib.trakt_views._now', return_value=datetime(2026, 12, 29, 12, tzinfo=timezone.utc))
        clock.start()
        self.addCleanup(clock.stop)

        def episode(show, number, stamp, title=None):
            return {'first_aired': stamp, 'show': {'ids': {'trakt': show}, 'title': '[B]Show ' + str(show)},
                    'episode': {'ids': {'trakt': 8000 + number}, 'title': title, 'season': 1, 'number': number}}

        late = episode(20, 4, '2027-01-01T02:30:00+01:00', 'Private [CR] episode')
        rows = [episode(20, 5, '2027-01-04T23:59:59Z'), late,
                episode(31, 3, '2026-12-31T20:00:00-04:00'),
                episode(20, 2, '2026-12-29T12:00:01Z'), episode(20, 1, '2026-12-29T12:00:00Z')]
        previous = self.service.hook
        self.service.hook = lambda host, method, path: ((200, rows) if path.startswith('/calendars/')
                                                        else previous(host, method, path))
        self.service.requests.clear()
        return rows

    def assert_calendar_day_reads(self, screen, selected=False):
        paths = ['/users/settings']
        if selected:
            paths.extend(['/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100',
                          '/users/me/lists/1/items?extended=full&page=1&limit=100',
                          '/users/synthetic-owner/lists/2/items?extended=full&page=1&limit=100'])
        paths.append('/calendars/my/shows/2026-12-29/7?extended=full')
        self.assertEqual(self.service.requests, [('api.trakt.tv', 'GET', path, None) for path in paths])
        self.assertEqual((screen.ends, screen.rows, screen.folders), ([(False, False)], [], []))
        self.assertEqual(screen.events.count(('close',)), 1)
        self.assertNotRegex(repr((screen.events, screen.details)), r'plugin://|synthetic-(account|owner|access)|8004')
        return [e for e in screen.events if e[0] == 'search_select'][1:]

    def test_calendar_days_year_rollover_order_boundaries_and_back_focus(self):
        self.calendar_day_fixture()
        ok, screen = self.invoke('?action=calendar_days', search_answers=[0, 3, 1, -1, 1, -1])
        self.assertTrue(ok)
        dates, episodes, again, back, after_empty = self.assert_calendar_day_reads(screen)
        self.assertEqual(dates[2], ('2026-12-29 UTC (1)', '2026-12-30 UTC (0)', '2026-12-31 UTC (0)',
                                    '2027-01-01 UTC (2)', '2027-01-02 UTC (0)', '2027-01-03 UTC (0)',
                                    '2027-01-04 UTC (1)', 'Find in this week…'))
        self.assertEqual(episodes[1:3], ('2027-01-01 UTC', ('00:00 UTC — (B)Show 31 — S1E3 — Episode S01E03',
                                                         '01:30 UTC — (B)Show 20 — S1E4 — Private (CR) episode')))
        self.assertEqual(again[1:3], episodes[1:3])
        self.assertEqual((again[-1], back[-1], after_empty[-1]), (1, 3, 1))
        detail, empty = screen.details
        self.assertIn('2027-01-01 01:30 UTC', ' '.join(detail))
        self.assertIn('Private (CR) episode', ' '.join(detail))
        self.assertIn('Watched status: unknown. No playable availability is established.', detail[1])
        self.assertIn('No upcoming episodes', empty[1])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Private [CR] episode', path.read_bytes())

    def test_calendar_days_selected_shows_exclude_movie_collision_and_report_skips(self):
        self.calendar_day_fixture(selected=True)
        ok, screen = self.invoke('?action=calendar_days', search_answers=[1, 3, -1, -1])
        self.assertTrue(ok)
        dates, episodes, _ = self.assert_calendar_day_reads(screen, selected=True)
        self.assertIn('unsupported entries skipped', dates[1])
        self.assertEqual(dates[2][3], '2027-01-01 UTC (1)')
        self.assertEqual(episodes[2], ('01:30 UTC — (B)Show 20 — S1E4 — Private (CR) episode',))
        self.assertNotIn('Show 31', repr(screen.events))

    def test_calendar_days_empty_snapshot_still_offers_seven_dates(self):
        self.calendar_day_fixture().clear()
        ok, screen = self.invoke('?action=calendar_days', search_answers=[0, 6, -1])
        self.assertTrue(ok)
        dates, back = self.assert_calendar_day_reads(screen)
        self.assertEqual(len(dates[2]), 7)
        self.assertTrue(all(label.endswith(' UTC (0)') for label in dates[2]))
        self.assertEqual(back[-1], 6)
        self.assertIn('No upcoming episodes', screen.details[0][1])

    def test_calendar_days_find_literal_episode_in_selected_week_preserves_scope_and_focus(self):
        rows = self.calendar_day_fixture(selected=True)
        for row in rows[1:3]:  # One selected show and one movie ID collision.
            row['episode']['title'] = 'Straße [CR] + Moon'
        query = '  STRASSE [cr] +  '
        ok, screen = self.invoke('?action=calendar_days', search_text=query, search_answers=[1, 7, 0, -1, -1])
        self.assertTrue(ok)
        dates, matches, again, back = self.assert_calendar_day_reads(screen, selected=True)
        label = '2027-01-01 01:30 UTC — (B)Show 20 — S1E4 — Straße (CR) + Moon'
        self.assertEqual(matches[1:], ('Matching episodes', (label,), 0))
        self.assertEqual(again, matches)
        self.assertEqual(back[1:], (dates[1], dates[2], 7))
        detail, = screen.details
        self.assertEqual(detail[1].splitlines()[0], label)
        self.assertIn('Watched status: unknown. No playable availability is established.', detail[1])
        self.assertNotIn('STRASSE', repr((screen.events, screen.details)))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'strasse', path.read_bytes().lower())

    def test_calendar_days_find_blank_no_match_and_invalid_query(self):
        self.calendar_day_fixture()
        for query in ('', '   ', '.*', '2027-01-01', 'private\ntext', 'x' * 129):
            with self.subTest(query=query):
                self.service.requests.clear()
                ok, screen = self.invoke('?action=calendar_days', search_text=query, search_answers=[0, 7, -1])
                choices = self.assert_calendar_day_reads(screen)
                prompts = [e[1] for e in screen.events if e[0] == 'input']
                self.assertEqual(len(prompts), 1)
                self.assertIn('local', prompts[0])
                if '\n' in query or len(query) > 128:
                    self.assertFalse(ok)
                    self.assertEqual(len(choices), 1)
                    self.assertNotIn(query, screen.details[0][1])
                    continue
                self.assertTrue(ok)
                dates, back = choices
                self.assertEqual(back[1:], (dates[1], dates[2], 7))
                if query.strip():
                    self.assertIn('No matching episodes', screen.details[0][1])
                else:
                    self.assertEqual(screen.details, [])

    def busy_calendar_fixture(self, selected=False):
        rows = self.calendar_day_fixture(selected)
        rows[:] = [{'first_aired': f'2026-12-29T{12 + n // 60:02d}:{n % 60:02d}:00Z',
                    'show': {'ids': {'trakt': 20}, 'title': 'Busy show'},
                    'episode': {'ids': {'trakt': 9000 + n}, 'title': f'Part {n}', 'season': 1, 'number': n}}
                   for n in range(62, 0, -1)]
        return rows

    def test_calendar_days_week_crosses_dates_without_jump_at_three_pages(self):
        rows = self.busy_calendar_fixture()
        rows[:] = rows[2:]
        for index, row in enumerate(reversed(rows)):
            row['first_aired'] = f'2026-12-{29 + index // 20}T13:{index % 20:02d}:00Z'
        ok, screen = self.invoke('?action=calendar_days', search_text='show',
                                 search_answers=[0, 0, -1, 7, 20, 21, -1, -1])
        self.assertTrue(ok)
        _, day, _, first, second, last, _ = self.assert_calendar_day_reads(screen)
        self.assertEqual((day[1], len(day[2])), ('2026-12-29 UTC', 20))
        self.assertEqual(first[2][20:], ('Next page',))
        self.assertTrue(second[2][0].startswith('2026-12-30 13:00 UTC'))
        self.assertEqual(second[2][20:], ('Previous page', 'Next page'))
        self.assertTrue(last[2][19].startswith('2026-12-31 13:19 UTC'))
        self.assertEqual(last[2][20:], ('Previous page',))

    def test_calendar_days_page_day_and_week_matches_without_rereading(self):
        self.busy_calendar_fixture()
        for index, title, prefix in ((0, '2026-12-29 UTC', ''), (7, 'Matching episodes', '2026-12-29 ')):
            with self.subTest(title=title):
                self.service.requests.clear()
                ok, screen = self.invoke('?action=calendar_days', search_text='buSY',
                    search_answers=[0, index, 20, 22, -1, 22, 3, 1, 2, -1, -1])
                self.assertTrue(ok)
                dates, first, second, jump, resumed, retry, last, again, previous, back = (
                    self.assert_calendar_day_reads(screen))
                self.assertEqual(first[1], title + ' — page 1')
                self.assertEqual(first[2][0], prefix + '12:01 UTC — Busy show — S1E1 — Part 1')
                self.assertEqual(first[2][20:], ('Next page', 'Go to page…'))
                self.assertEqual(second[2][20:], ('Previous page', 'Next page', 'Go to page…'))
                self.assertEqual(jump[2][-1], 'Page 4 — 61–62')
                self.assertEqual(jump[-1], 1)
                self.assertEqual(resumed[2:], (second[2], 22))
                self.assertEqual(retry, jump)
                self.assertEqual(last[1], title + ' — page 4')
                self.assertEqual(last[2][1:], (prefix + '13:02 UTC — Busy show — S1E62 — Part 62',
                                              'Previous page', 'Go to page…'))
                self.assertEqual(again[2:], (last[2], 1))
                self.assertEqual(previous[1], title + ' — page 3')
                self.assertEqual(back[2:], (dates[2], index))
                self.assertEqual(screen.details[0][1].splitlines()[0],
                                 '2026-12-29 13:02 UTC — Busy show — S1E62 — Part 62')

    def test_calendar_days_abort_or_account_change_during_keyboard_hides_matches(self):
        self.calendar_day_fixture(selected=True)
        for change in ('abort', 'choose', 'disconnect'):
            def interrupt(screen):
                if change == 'abort':
                    screen.abort = True
                else:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

            ok, screen = self.invoke('?action=calendar_days', search_text='Private', search_answers=[1, 7],
                                     on_search_input=interrupt)
            self.assertFalse(ok)
            self.assertEqual([e[0] for e in screen.events if e[0] in ('input', 'search_select')],
                             ['search_select', 'search_select', 'input'])
            self.assertNotIn('Private', repr((screen.events, screen.details)))
            if change == 'abort':
                self.assertEqual(screen.details, [])
            else:
                self.assertIn('changed', screen.details[0][1])

    def test_calendar_days_invalid_jump_or_changed_selection_never_opens_next_page(self):
        self.busy_calendar_fixture(selected=True)
        for answer, change in ((True, None), (4, None), (3, 'choose'), (3, 'disconnect')):
            def interrupt(screen):
                if screen.events[-1][1] == 'Go to page' and change:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

            ok, screen = self.invoke('?action=calendar_days', search_text='show', search_answers=[1, 7, 21, answer],
                                     on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual([e[1] for e in screen.events if e[0] == 'search_select'][-1], 'Go to page')
            self.assertNotIn('Part 62', repr((screen.events, screen.details)))
            if change:
                self.assertIn('changed', screen.details[0][1])

    def test_calendar_days_reject_invalid_answers_and_suppress_stale_metadata(self):
        self.calendar_day_fixture(selected=True)
        for answers in ([0, 8], [0, True], [0, 0, 1], [0, 0, False]):
            self.service.requests.clear()
            ok, screen = self.invoke('?action=calendar_days', search_answers=answers)
            self.assertFalse(ok)
            self.assertEqual(len(self.assert_calendar_day_reads(screen)), len(answers) - 1)
            self.assertNotIn('S1E', repr(screen.details))

        def change(screen):
            if sum(e[0] == 'search_select' for e in screen.events) == len(answers):
                if answers[0]:
                    self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
                else:
                    self.assertTrue(self.invoke('?action=disconnect')[0])

        for answers in ([1, 3], [0, 3, 1]):
            ok, screen = self.invoke('?action=calendar_days', search_answers=answers, on_search_select=change)
            self.assertFalse(ok)
            self.assertIn('changed', screen.details[0][1])
            self.assertNotIn('Private', repr(screen.details))
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), len(answers))

    def test_calendar_days_cancel_invalid_window_duplicate_and_error_never_show_partial_results(self):
        rows = self.calendar_day_fixture()
        outside = dict(rows[0], first_aired='2027-01-05T00:00:00Z')
        for case in ('outside', 'duplicate', 'cancel', 'failed'):
            self.service.requests.clear()

            def configure(screen):
                def respond(host, method, path):
                    if path.startswith('/calendars/'):
                        if case == 'cancel':
                            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
                            return 200, rows
                        if case == 'failed':
                            return 503, {'error': 'Private failure'}
                        return 200, rows + [outside if case == 'outside' else rows[0]]
                self.service.hook = respond

            with self.subTest(case=case):
                ok, screen = self.invoke('?action=calendar_days', search_answers=[0], setup_screen=configure)
                self.assertFalse(ok)
                self.assertEqual(self.assert_calendar_day_reads(screen), [])
                self.assertEqual(bool(screen.details), case != 'cancel')
                self.assertNotIn('Private', repr(screen.details))

    def test_personal_calendar_reopens_without_lists_and_rechecks_current_details(self):
        self.invoke('?action=connect')
        original = self.service.respond
        calendar_path = '/calendars/my/shows/2026-11-14/7?extended=full'
        state = ['content']
        future = [
            {'first_aired': '2026-11-15T18:00:00Z',
             'show': {'ids': {'trakt': 20}, 'title': 'Synthetic show A', 'year': 2026},
             'episode': {'ids': {'trakt': 21}, 'title': 'Synthetic episode A',
                         'season': 1, 'number': 2, 'first_aired': '2026-11-15T18:00:00Z'}},
            {'first_aired': '2026-11-14T13:00:00Z',
             'show': {'ids': {'trakt': 30}, 'title': 'Synthetic show B', 'year': 2026},
             'episode': {'ids': {'trakt': 31}, 'title': 'Synthetic episode B',
                         'season': 2, 'number': 3, 'first_aired': '2026-11-14T13:00:00Z'}}]
        def respond(host, method, path, body, headers):
            if path == calendar_path:
                if state[0] == 'failed':
                    return 403, {}
                return 200, future if state[0] == 'content' else []
            return original(host, method, path, body, headers)
        self.service.respond = respond
        start = len(self.service.requests)
        with patch('resources.lib.trakt_library.trakt_views._now',
                   return_value=datetime(2026, 11, 14, 12, tzinfo=timezone.utc)):
            success, sources = self.invoke('?route=trakt_calendar_sources')
            self.assertTrue(success)
            self.assertEqual(len(sources.rows), 2)
            self.assertTrue(all(request[2] == '/users/settings'
                                for request in self.service.requests[start:]))
            feed = sources.rows[0][0]
            self.assertIn('route=trakt_calendar&', feed)
            self.assertNotIn('2026-', feed)
            for _ in range(2):
                success, rows = self.invoke('?' + urlsplit(feed).query)
                self.assertTrue(success)
                self.assertEqual(len(rows.rows), 2)
                self.assertEqual(rows.rows[0][1].label, '2026-11-14 13:00 UTC — Synthetic show B — S2E3 — Synthetic episode B')
                self.assertEqual(rows.rows[1][1].label, '2026-11-15 18:00 UTC — Synthetic show A — S1E2 — Synthetic episode A')
                self.assertEqual(dict(rows.rows[0][1].actions)['Open personal calendar'], 'Container.Update(' + feed + ')')
                self.assertEqual([item.tag.values['episode'] for _, item, _ in rows.rows], [3, 2])
                self.assertEqual([item.tag.values['season'] for _, item, _ in rows.rows], [2, 1])
                self.assertEqual([item.tag.values['ids'] for _, item, _ in rows.rows],
                                 [({'trakt': '31', 'tvshow.trakt': '30'}, 'trakt'),
                                  ({'trakt': '21', 'tvshow.trakt': '20'}, 'trakt')])
                for _, item, folder in rows.rows:
                    self.assertFalse(folder)
                    self.assertEqual(item.tag.values['type'], 'episode')
                    self.assertNotIn('playcount', item.tag.values)
                self.assertFalse(any(event[0] in {'confirm', 'open'} for event in rows.events))
            detail = rows.rows[0][0]
            self.assertIn('route=trakt_calendar_details', detail)
            success, screen = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertTrue(screen.details)
            self.assertEqual(screen.details[-1][0], rows.rows[0][1].label)
            self.assertIn('2026-11-14T13:00:00+00:00', screen.details[-1][1])
            self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
            self.assertEqual(sum(event[0] == 'open' for event in screen.events), 1)
            self.assertEqual(sum(event[0] == 'close' for event in screen.events), 1)
            self.assertEqual(self.invoke('?route=trakt_calendar_sources')[1].rows[0][0], feed)
            state[0] = 'empty'
            self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
            success, empty = self.invoke('?' + urlsplit(feed).query)
            self.assertTrue(success)
            self.assertEqual(empty.rows, [])
            state[0] = 'failed'
            success, failed = self.invoke('?' + urlsplit(feed).query)
            self.assertFalse(success)
            self.assertEqual(failed.rows, [])
            self.assertFalse(failed.ends[-1][0])
        reads = self.service.requests[start:]
        self.assertTrue(reads)
        self.assertTrue(all(request[1] == 'GET' for request in reads))
        self.assertTrue(all(request[2] in {'/users/settings', calendar_path} for request in reads))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertEqual(len(self.service.requests), before)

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

    def test_compare_shows_and_movies_require_explicit_history_consent_before_access(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        _, widgets = self.invoke('?route=trakt_widget_menu')
        for media in ('show', 'movie'):
            action = '?action=compare_' + media + 's'
            self.assertEqual([(url, item.label, folder) for url, item, folder in menu.rows if action in url],
                             [('plugin://' + video.ADDON_ID + '/' + action,
                               f'Compare {media} progress (reads Trakt history)', False)])
            self.assertFalse(any(action in url for url, _, _ in widgets.rows))
            for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
                ok, screen = self.invoke(action, **kwargs)
                self.assertFalse(ok)
                [(event, _, prompt)] = screen.events
                self.assertEqual(event, 'confirm')
                for word in ('trakt', 'history', 'pauses', 'selected lists', 'many requests'):
                    self.assertIn(word, prompt.lower())
                self.assertEqual(screen.ends, [(False, False)])
        self.assertEqual((self.factories, self.paths, self.service.requests), ([], [], []))
        self.assertFalse(self.profile.exists())

    def test_compare_shows_matches_widget_order_and_overlaps_with_one_guarded_read(self):
        state = self.next_fixture(second_show_episodes=3)
        state['paused'] = True
        original = self.service.respond

        def respond(host, method, path, body, headers):
            status, data = original(host, method, path, body, headers)
            if path.startswith('/shows/30/progress/'):
                data['seasons'][0]['episodes'].pop(0)  # Unknown E1 alongside paused E2.
            if path == '/shows/30/seasons/1?extended=full':
                data[2]['first_aired'] = '2098-01-01T00:00:00Z'
            if path.startswith('/sync/playback?'):
                data.append({'type': 'episode', 'progress': 30, 'paused_at': '2026-11-14T00:00:00Z',
                             'episode': {'ids': {'trakt': 302}, 'season': 1, 'number': 2},
                             'show': {'ids': {'trakt': 30}}})
            if '/synthetic-owner/' in path:
                data.append({'type': 'person', 'person': {'ids': {'trakt': 999}}})
            return status, data

        self.service.respond = respond
        # Derive reference labels and one full-load request trace from the existing saved folders.
        expected = []
        for feed, target in self.dashboard_views().items():
            start = len(self.service.requests)
            ok, widget = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(ok)
            if feed == 'dashboard_all':
                reads = self.service.requests[start:]
            expected.append(tuple(item.label for _, item, _ in widget.rows))
        self.assertEqual([len(group) for group in expected], [2, 2, 0, 0, 2, 2, 1, 0])
        self.assertIn('Synthetic show 20', expected[0][0])
        for group in (4, 5, 6):
            self.assertIn('Synthetic show 30', expected[group][0])
        self.assertEqual(len(reads), 12)
        self.assertTrue(all(r[1] == 'GET' and r[3] is None for r in reads))
        start = len(self.service.requests)
        answers = [0, 1, -1, 1, -1, 2, 3, 4, -1, 5, -1, 6, -1, 7, -1]
        ok, screen = self.invoke('?action=compare_shows', search_answers=answers)
        self.assertTrue(ok)
        self.assertEqual(self.service.requests[start:], reads)
        self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
        self.assertEqual(screen.events.count(('close',)), 1)
        choices = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(len(choices), len(answers))
        self.assertIn('unsupported entries skipped', choices[0][1])
        self.assertEqual(choices[0][2], ('All (2)', 'In progress (2)', 'Not started (0)', 'Caught up (0)',
                                        'With upcoming episodes (2)', 'With paused episodes (2)',
                                        'Unknown watch status (1)', 'No known aired episodes (0)'))
        for index, group in ((1, 0), (4, 1), (8, 4), (10, 5), (12, 6)):
            self.assertEqual(choices[index][2], expected[group])
        self.assertEqual(choices[2][2:], (expected[0], 1))
        self.assertEqual([choices[i][-1] for i in (3, 5, 6, 7, 9, 11, 13, 14)], list(range(8)))
        detail, *empty = screen.details
        for field in ('Synthetic show 30', 'Unknown watch status: 1', 'Next S01E02',
                      'Latest pause S01E02', 'Upcoming S01E03'):
            self.assertIn(field, ' '.join(detail))
        self.assertEqual(len(empty), 3)
        for _, text in empty:
            self.assertIn('No shows in this group', text)
        self.assertNotRegex(repr((screen.events, screen.details)), r'plugin://|synthetic-owner|[a-f0-9]{64}')
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Synthetic show', path.read_bytes())

    def test_compare_shows_stale_selection_disconnect_and_invalid_answers_hide_details(self):
        self.next_fixture()
        for answers, change in (([False], None), ([8], None), ([0, 2], None), ([0, True], None),
                                ([0], 'choose'), ([0, 0], 'abort'), ([0, 0], 'disconnect')):
            def interrupt(screen):
                if sum(e[0] == 'search_select' for e in screen.events) != len(answers):
                    return
                if change == 'choose':
                    self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
                elif change == 'disconnect':
                    self.assertTrue(self.invoke('?action=disconnect')[0])
                elif change == 'abort':
                    screen.abort = True
            ok, screen = self.invoke('?action=compare_shows', search_answers=answers, on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual(sum(e[0] == 'search_select' for e in screen.events), len(answers))
            self.assertNotRegex(repr(screen.details), r'Synthetic show|Remaining:|Next S')
            if change == 'abort':
                self.assertEqual(screen.details, [])
            elif change:
                self.assertIn('changed', screen.details[0][1])

    def test_compare_shows_and_unwatched_by_show_late_failure_and_cancel_hide_partial_results(self):
        state = self.next_fixture()
        for cancel in (False, True):
            state['failed'] = not cancel
            def configure(screen):
                def interrupt(host, method, path):
                    if cancel and path.startswith('/shows/30/progress/'):
                        screen.cancel = True
                self.service.hook = interrupt
            for action in ('compare_shows', 'unwatched_by_show'):
                ok, screen = self.invoke('?action=' + action, setup_screen=configure)
                self.assertFalse(ok)
                self.assertEqual(screen.events.count(('close',)), 1)
                self.assertFalse(any(e[0] == 'search_select' for e in screen.events))
                self.assertEqual(bool(screen.details), not cancel)
                self.assertNotRegex(repr(screen.details), r'Synthetic show|Synthetic episode|Remaining:|Next S')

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

    @patch('resources.lib.trakt_views._now', return_value=datetime(2027, 1, 1, tzinfo=timezone.utc))
    def test_dashboard_highlights_link_to_current_season_and_invalidate_saved_links(self, clock):
        state = self.next_fixture()
        state['paused'] = True
        views = self.dashboard_views()
        before = len(self.service.requests)
        for feed, highlight, label in [('dashboard_paused', 'Latest pause S01E02 — 25%', 'With paused episodes'),
                ('dashboard_upcoming', 'Upcoming S01E03 — 2099-01-01 00:00 UTC', 'With upcoming episodes')]:
            success, shows = self.invoke('?' + urlsplit(views[feed]).query)
            self.assertTrue(success)
            [(detail, item, folder)] = shows.rows
            self.assertFalse(folder)
            self.assertIn(highlight, item.label)
            self.assertIn(highlight, item.tag.values['plot'])
            success, details = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertIn(highlight, details.details[-1][1])
            command = dict(item.actions)['Open season 1 (reads Trakt history)']
            target = command[len('Container.Update('):-1]
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_feed_episodes')
            self.assertEqual(set(params), {'ref', 'item', 'feed', 'season'})
            self.assertEqual(params['feed'], feed)
            self.assertEqual(params['season'], 1)
            success, episodes = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            self.assertEqual(len(episodes.rows), 3)
            episode, tile, _ = episodes.rows[0]
            self.assertIn(('Open show progress (' + label + ')', 'Container.Update(' + views[feed] + ')'),
                          tile.actions)
            if feed == 'dashboard_paused':
                state['paused'] = False
            else:
                clock.return_value = datetime(2099, 1, 1, tzinfo=timezone.utc)
            for saved in (detail, target, episode):
                success, result = self.invoke('?' + urlsplit(saved).query)
                self.assertFalse(success)
                self.assertEqual(result.rows, [])
                self.assertNotIn('Synthetic', str(result.details))
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[before:]))

    def test_dashboard_shows_recheck_progress_on_details_and_season_links(self):
        state = self.next_fixture()
        state['paused'] = True
        views = self.dashboard_views()
        start = len(self.service.requests)
        success, shows = self.invoke('?' + urlsplit(views['dashboard_all']).query)
        self.assertTrue(success)
        self.assertCountEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in shows.rows], ['20', '30'])
        self.assertTrue(all(not folder and item.tag.values['type'] == 'tvshow' for _, item, folder in shows.rows))
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in shows.events))
        paths = [urlsplit(req[2]).path for req in self.service.requests[start:]]
        for path in ('/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items', '/sync/playback',
                     '/shows/20/progress/watched', '/shows/30/progress/watched', '/shows/20/seasons/1'):
            self.assertEqual(paths.count(path), 1)
        success, new = self.invoke('?' + urlsplit(views['dashboard_new']).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in new.rows], ['30'])
        started = views['dashboard_started']
        success, active = self.invoke('?' + urlsplit(started).query)
        self.assertTrue(success)
        [(detail, item, _)] = active.rows
        self.assertIn('1/2 aired watched', item.label)
        self.assertIn('Next S01E02', item.label)
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_dashboard_details')
        self.assertEqual(params['feed'], 'dashboard_started')
        self.assertRegex(params['item'], r'^[a-f0-9]{64}$')
        success, info = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        for field in ('Watched: 1/2 aired', 'Remaining: 1', 'Paused: 1', 'Upcoming: 1', 'Next S01E02'):
            self.assertIn(field, info.details[-1][1])
        command = dict(item.actions)['Browse seasons (reads Trakt history)']
        seasons = command[len('Container.Update('):-1]
        self.assertEqual(routes.parse(urlsplit(seasons).query), ('trakt_feed_seasons', params))
        success, listing = self.invoke('?' + urlsplit(seasons).query)
        self.assertTrue(success)
        [(episodes, season, _)] = listing.rows
        self.assertEqual(season.tag.values['ids'][0]['tvshow.trakt'], '20')
        self.assertIn(('Open show progress (In progress)', 'Container.Update(' + started + ')'), season.actions)
        before = len(self.service.requests)
        success, listing = self.invoke('?' + urlsplit(episodes).query)
        self.assertTrue(success)
        self.assertEqual([tile.tag.values['episode'] for _, tile, _ in listing.rows], [1, 2, 3])
        nested_paths = [urlsplit(req[2]).path for req in self.service.requests[before:]]
        for path in ('/sync/playback', '/shows/20/progress/watched', '/shows/20/seasons/1'):
            self.assertEqual(nested_paths.count(path), 1)
        episode = listing.rows[1][0]
        success, episode_info = self.invoke('?' + urlsplit(episode).query)
        self.assertTrue(success)
        self.assertIn('Synthetic episode 202', episode_info.details[-1][0])

        # Both aired episodes are now watched. A stale pause and a future episode remain.
        def completed(host, method, path):
            if path.startswith('/shows/20/progress/watched?'):
                return 200, {'seasons': [{'number': 1, 'episodes': [
                    {'number': n, 'completed': n < 3} for n in (1, 2, 3)]}]}
            return None
        self.service.hook = completed
        for saved in (detail, seasons, episodes, episode):
            success, stale = self.invoke('?' + urlsplit(saved).query)
            self.assertFalse(success)
            self.assertEqual(stale.rows, [])
            self.assertNotIn('Synthetic', str(stale.details))
        success, caught = self.invoke('?' + urlsplit(views['dashboard_current']).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in caught.rows], ['20'])
        self.assertIn('2/2 aired watched', caught.rows[0][1].label)
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[start:]))

    def test_dashboard_late_history_failure_and_unknown_progress_remain_distinct(self):
        state = self.next_fixture(second_show_episodes=2)
        views = self.dashboard_views()
        state['failed'] = True
        success, failed = self.invoke('?' + urlsplit(views['dashboard_all']).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        state['failed'] = False
        evidence = []
        def unknown(host, method, path):
            if path.startswith('/shows/30/progress/watched?'):
                return 200, {'seasons': [{'number': 1, 'episodes': evidence}]}
            return None
        self.service.hook = unknown
        success, recovered = self.invoke('?' + urlsplit(views['dashboard_all']).query)
        self.assertTrue(success)
        self.assertEqual(len(recovered.rows), 2)
        detail = next(url for url, item, _ in recovered.rows if item.tag.values['ids'][0]['trakt'] == '30')
        success, info = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Unknown watch status: 2', info.details[-1][1])
        self.assertIn('Next unknown', info.details[-1][1])
        # One known unwatched episode establishes a candidate but cannot rule out prior viewing.
        evidence.append({'number': 2, 'completed': False})
        success, mixed = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Progress: Unknown', mixed.details[-1][1])
        self.assertIn('Unknown watch status: 1', mixed.details[-1][1])
        self.assertIn('Next S01E02', mixed.details[-1][1])
        for feed in ('dashboard_new', 'dashboard_current'):
            success, empty = self.invoke('?' + urlsplit(views[feed]).query)
            self.assertTrue(success)
            self.assertEqual(empty.rows, [])
            self.assertEqual(empty.ends, [(True, False)])

    def test_unwatched_by_show_requires_consent_before_profile_and_history(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        _, widgets = self.invoke('?route=trakt_widget_menu')
        action = '?action=unwatched_by_show'
        self.assertEqual([(url, item.label, folder) for url, item, folder in menu.rows if action in url],
                         [('plugin://' + video.ADDON_ID + '/' + action,
                           'Browse unwatched episodes by show (reads Trakt history)', False)])
        self.assertFalse(any(action in url for url, _, _ in widgets.rows))
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            ok, screen = self.invoke(action, **kwargs)
            self.assertFalse(ok)
            [(event, _, prompt)] = screen.events
            self.assertEqual(event, 'confirm')
            for word in ('trakt', 'history', 'pauses', 'selected lists', 'many requests'):
                self.assertIn(word, prompt.lower())
            self.assertEqual(screen.ends, [(False, False)])
        self.assertEqual((self.factories, self.paths, self.service.requests), ([], [], []))
        self.assertFalse(self.profile.exists())

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 11, 15, tzinfo=timezone.utc))
    def test_unwatched_by_show_reuses_widget_order_but_separates_next_and_pause(self, _clock):
        state = self.next_fixture(second_show_episodes=2)
        state['paused'] = True

        def respond(host, method, path):
            if path.startswith('/shows/20/progress/'):
                return 200, {'seasons': [{'number': 1, 'episodes': [
                    {'number': number, 'completed': False} for number in (1, 2, 3)]}]}
            if path.startswith('/shows/30/progress/'):
                # E1 has unknown watch status and must not be inferred unwatched.
                return 200, {'seasons': [{'number': 1, 'episodes': [{'number': 2, 'completed': False}]}]}

        self.service.hook = respond
        views = self.selected_episode_views()
        expected = []
        for feed in ('selected_unwatched', 'next', 'selected_continue'):
            start = len(self.service.requests)
            ok, widget = self.invoke('?' + urlsplit(views[feed][0]).query)
            self.assertTrue(ok)
            if feed == 'selected_unwatched':
                reads = self.service.requests[start:]
            expected.append(tuple(item.label for _, item, _ in widget.rows))
        self.assertEqual(len(reads), 12)
        self.assertTrue(all(method == 'GET' and body is None for _, method, _, body in reads))
        self.assertEqual([group[-1].split()[-1] for group in expected], ['201', '201', '202'])
        start = len(self.service.requests)
        answers = [0, -1, 1, -1, 2, -1, 3, 1, -1, 4, -1, -1]
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=answers)
        self.assertTrue(ok)
        self.assertEqual(self.service.requests[start:], reads)
        self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
        groups, all_rows, _, next_rows, _, paused, _, story, back, restored, other, _ = [
            e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(groups[2], ('All (3)', 'Next (2)', 'Continue (1)',
                                     'Synthetic show 20 (2)', 'Synthetic show 30 (1)'))
        self.assertEqual([all_rows[2], next_rows[2], paused[2]], expected)
        self.assertEqual(story[2], ('Synthetic show 20 — S1E1 — Synthetic episode 201',
                                    'Synthetic show 20 — S1E2 — Synthetic episode 202'))
        self.assertEqual(other[2], ('Synthetic show 30 — S1E2 — Synthetic episode 302',))
        self.assertEqual(back[2:], (story[2], 1))
        self.assertEqual(restored[2:], (groups[2], 3))
        [(_, detail)] = screen.details
        for field in (story[2][1], 'Watch status: unwatched', 'Aired 2020-01-01 00:00 UTC',
                      'Unfinished progress: 25%', 'Last paused: 2026-11-13 00:00 UTC'):
            self.assertIn(field, detail)
        self.assertNotRegex(repr((screen.events, screen.details)), r'plugin://|synthetic-owner|[a-f0-9]{64}')
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Synthetic episode', path.read_bytes())

    def test_unwatched_by_show_keeps_separate_escaped_names_and_empty_continue(self):
        self.next_fixture()
        def respond(host, method, path):
            if '/items?' in path:
                return 200, [{'type': 'show', 'show': {'ids': {'trakt': ident}, 'title': title}}
                             for ident, title in ((30, '(HD)Twin'), (20, '[HD]Twin'))] + [
                                 {'type': 'person', 'person': {'ids': {'trakt': 9001}}}]
        self.service.hook = respond
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[2, 3, -1, 4, -1, -1])
        self.assertTrue(ok)
        groups, again, first, _, second, _ = [e for e in screen.events if e[0] == 'search_select']
        self.assertIn('unsupported entries skipped', groups[1])
        self.assertEqual(groups[2], ('All (2)', 'Next (2)', 'Continue (0)',
                                     'Show 1 — (HD)Twin (1)', 'Show 2 — (HD)Twin (1)'))
        self.assertEqual(again[2:], (groups[2], 2))
        self.assertIn('No known aired unwatched episodes', screen.details[0][1])
        self.assertEqual(first[2], ('Show 1 — (HD)Twin — S1E2 — Synthetic episode 202',))
        self.assertEqual(second[2], ('Show 2 — (HD)Twin — S1E1 — Synthetic episode 301',))

    def unwatched_seasons_fixture(self, first=23):
        state = self.next_fixture(second_show_episodes=first)

        def respond(host, method, path):
            if path == '/shows/30/seasons?extended=full':
                return 200, [{'number': n, 'ids': {'trakt': 900 + n}, 'episode_count': count}
                             for n, count in ((4, 4), (2, 1), (1, first))]
            if path.startswith('/shows/30/progress/'):
                # S2 is complete. S4 begins with one watched episode and one unknown.
                return 200, {'seasons': [{'number': season, 'episodes': [
                    {'number': n, 'completed': season != 1 and n == 1} for n in numbers]}
                    for season, numbers in ((1, range(1, first + 1)), (2, [1]), (4, [1, 3, 4]))]}
            for season, count in ((2, 1), (4, 4)):
                if path == f'/shows/30/seasons/{season}?extended=full':
                    return 200, [{'season': season, 'number': n, 'ids': {'trakt': 1000 * season + n},
                                  'title': f'Chapter {n}', 'first_aired': '2022-01-01T00:00:00Z'}
                                 for n in range(1, count + 1)]

        self.service.hook = respond
        self.service.requests.clear()
        return state

    def test_unwatched_by_show_jumps_to_first_qualifying_episode_and_restores_focus(self):
        self.unwatched_seasons_fixture()
        reads = []
        answers = [0, -1, 3, -1, 4, 21, 1, 2, 5, -1, 5, 0, -1, -1]
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=answers,
                                 on_search_select=lambda _: reads.append(len(self.service.requests)))
        self.assertTrue(ok)
        self.assertEqual(reads, [14] * len(answers))
        self.assertEqual(len(self.service.requests), 14)
        self.assertTrue(all(method == 'GET' and body is None for _, method, _, body in self.service.requests))
        groups, all_rows, _, single, _, first, picker, last, back, focused, cancel, retry, start, restored = [
            e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(all_rows[2][20:], ('Next page',))
        self.assertEqual(len(single[2]), 1)
        self.assertEqual(first[2][20:], ('Next page', 'Go to season…'))
        self.assertEqual(picker[1:], ('Go to season', ('Season 1 (22)', 'Season 4 (2)'), 0))
        self.assertEqual(last[1], 'Synthetic show 30 — page 2')
        self.assertEqual(last[3], 2)
        self.assertEqual(last[2][2:], ('Synthetic show 30 — S4E3 — Chapter 3',
                                       'Synthetic show 30 — S4E4 — Chapter 4', 'Previous page', 'Go to season…'))
        self.assertEqual(screen.details[0][1].splitlines()[0], last[2][2])
        self.assertEqual(back, last)
        self.assertEqual(focused[1:], (picker[1], picker[2], 1))
        self.assertEqual(cancel[1:], (last[1], last[2], 5))
        self.assertEqual(retry, picker)
        self.assertEqual(start, first)
        self.assertEqual(restored[2:], (groups[2], 4))

    def test_unwatched_by_show_single_show_aggregates_keep_their_own_order_without_season_jumps(self):
        state = self.unwatched_seasons_fixture(first=1)
        state['remove'] = True
        original = self.service.hook

        def respond(host, method, path):
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'episode', 'progress': 30, 'paused_at': f'2026-11-1{season}T00:00:00Z',
                              'episode': {'ids': {'trakt': ident}, 'season': season, 'number': number},
                              'show': {'ids': {'trakt': 30}}} for season, number, ident in ((1, 1, 301), (4, 3, 4003))]
            return original(host, method, path)

        self.service.hook = respond
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[0, -1, 1, -1, 2, -1, 3, 3, 1, -1, -1])
        self.assertTrue(ok)
        groups, all_rows, _, next_rows, _, paused, _, show, _, jumped, _ = [
            e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(groups[2], ('All (3)', 'Next (1)', 'Continue (2)', 'Synthetic show 30 (3)'))
        self.assertEqual(len(all_rows[2]), 3)
        self.assertEqual(next_rows[2], (show[2][0],))
        self.assertEqual(paused[2], (show[2][1], show[2][0]))
        self.assertEqual(jumped[2:], (show[2], 1))

    def test_unwatched_by_show_season_picker_rejects_invalid_or_interrupted_choices(self):
        self.unwatched_seasons_fixture(first=1)
        for answer, change in ((True, None), (2, None), (1, 'abort'), (1, 'choose'), (1, 'disconnect')):
            def interrupt(screen):
                if screen.events[-1][1] != 'Go to season':
                    return
                if change == 'abort':
                    screen.abort = True
                elif change:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

            ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[4, 3, answer],
                                     on_search_select=interrupt)
            self.assertFalse(ok)
            _, page, picker = [e for e in screen.events if e[0] == 'search_select']
            self.assertEqual(page[2][3:], ('Go to season…',))
            self.assertEqual(picker[1:], ('Go to season', ('Season 1 (1)', 'Season 4 (2)'), 0))
            self.assertNotIn('Chapter', repr(screen.details))
            if change == 'abort':
                self.assertEqual(screen.details, [])
            elif change:
                self.assertIn('changed', screen.details[0][1])

    def test_unwatched_by_show_unknown_watch_status_and_dates_leave_empty_groups(self):
        self.next_fixture()
        def respond(host, method, path):
            if path.startswith('/shows/20/progress/'):
                return 200, {'seasons': []}
            if path == '/shows/30/seasons/1?extended=full':
                return 200, [{'season': 1, 'number': 1, 'ids': {'trakt': 301}, 'title': 'Private undated'}]
        self.service.hook = respond
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[0, -1])
        self.assertTrue(ok)
        groups, _ = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(groups[2], ('All (0)', 'Next (0)', 'Continue (0)'))
        self.assertIn('unknown dates or watch status', screen.details[0][1])
        self.assertNotRegex(repr((screen.details, screen.events)), r'Synthetic episode|Private undated')

    def test_unwatched_by_show_rejects_invalid_choices_and_stale_episode_or_page(self):
        self.next_fixture(second_show_episodes=22)
        for answers, change in (([False], None), ([3, 1], None), ([4, 20], 'choose'),
                                ([0, 0], 'abort'), ([1, 0], 'disconnect')):
            def interrupt(screen):
                if sum(e[0] == 'search_select' for e in screen.events) != len(answers):
                    return
                if change == 'abort':
                    screen.abort = True
                elif change:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
            ok, screen = self.invoke('?action=unwatched_by_show', search_answers=answers, on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual(sum(e[0] == 'search_select' for e in screen.events), len(answers))
            self.assertNotRegex(repr(screen.details), r'Synthetic episode|Watch status:')
            if change == 'abort':
                self.assertEqual(screen.details, [])
            elif change:
                self.assertIn('changed', screen.details[0][1])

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

    @patch('resources.lib.trakt_views._now', return_value=datetime(2021, 1, 1, tzinfo=timezone.utc))
    def test_selected_windows_share_reads_and_expire_nested_links_after_restart(self, clock):
        self.next_fixture(second_show_episodes=23)
        views = self.selected_episode_views()
        start = len(self.service.requests)
        for feed in ('selected_recent_7', 'selected_recent_30', 'selected_today', 'selected_upcoming_7'):
            future = feed == 'selected_upcoming_7'
            clock.return_value = datetime(2020, 12, 31, tzinfo=timezone.utc) if future else datetime(
                2021, 1, 1, tzinfo=timezone.utc)
            target, page = views[feed]
            success, result = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            # Episode 3 of each show is dated 2099 and outside these windows.
            self.assertEqual(len(result.rows), 22)
            self.assertIn('2021-01-01 00:00 UTC', result.rows[0][1].label)
            success, first = self.invoke('?' + urlsplit(page).query)
            self.assertTrue(success)
            success, second = self.invoke('?' + urlsplit(first.rows[-1][0]).query)
            self.assertTrue(success)
            self.assertEqual(second.rows[-1][0], result.rows[-1][0])
            detail, item, _ = second.rows[-1]
            self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
            action = dict(item.actions)['Browse seasons (reads Trakt history)']
            seasons = action[len('Container.Update('):-1]
            success, listing = self.invoke('?' + urlsplit(seasons).query)
            self.assertTrue(success)
            episodes = listing.rows[0][0]
            before = len(self.service.requests)
            success, listing = self.invoke('?' + urlsplit(episodes).query)
            self.assertTrue(success)
            self.assertEqual(len(listing.rows), 23)
            episode, tile, _ = listing.rows[-1]
            self.assertIn('Container.Update(' + target + ')', dict(tile.actions).values())
            paths = [urlsplit(req[2]).path for req in self.service.requests[before:]]
            for path in ('/sync/playback', '/shows/30/progress/watched', '/shows/30/seasons/1'):
                self.assertEqual(paths.count(path), 1)
            clock.return_value = datetime(2021, 2, 1, tzinfo=timezone.utc)
            for saved in (detail, seasons, episodes, episode):
                success, stale = self.invoke('?' + urlsplit(saved).query)
                self.assertFalse(success)
                self.assertEqual(stale.rows, [])
                self.assertNotIn('Synthetic', str(stale.details))
        reads = self.service.requests[start:]
        self.assertTrue(all(req[1] == 'GET' and not req[2].startswith('/calendars/') for req in reads))

    def test_selected_episode_rows_join_overlapping_lists_once_and_revalidate_nested_links(self):
        state = self.next_fixture()
        state['paused'] = True
        views = self.selected_episode_views()
        for feed, expected in [('selected_continue', ['202']), ('next', ['202', '301']),
                               ('selected_upcoming', ['203']), ('selected_unwatched', ['202', '301'])]:
            with self.subTest(feed=feed):
                start = len(self.service.requests)
                target, page = views[feed]
                success, listing = self.invoke('?' + urlsplit(target).query)
                self.assertTrue(success)
                self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in listing.rows], expected)
                self.assertFalse(any(event[0] in {'confirm', 'open'} for event in listing.events))
                paths = [urlsplit(req[2]).path for req in self.service.requests[start:]]
                self.assertEqual(paths.count('/sync/playback'), 1)
                for show in (20, 30):
                    self.assertEqual(paths.count(f'/shows/{show}/progress/watched'), 1)
                    self.assertEqual(paths.count(f'/shows/{show}/seasons/1'), 1)
                self.assertFalse(any(path.startswith('/calendars/') for path in paths))
                detail, item, folder = listing.rows[0]
                self.assertFalse(folder)
                route, params = routes.parse(urlsplit(detail).query)
                self.assertEqual(route, 'trakt_selected_details')
                self.assertEqual(params['feed'], feed)
                self.assertEqual(dict(item.actions)['Open paged list'], 'Container.Update(' + page + ')')
                if feed == 'selected_continue':
                    continued = detail
                    command = dict(item.actions)['Browse seasons (reads Trakt history)']
                    seasons = command[len('Container.Update('):-1]
                    self.assertEqual(routes.parse(urlsplit(seasons).query), ('trakt_feed_seasons', params))

        success, info = self.invoke('?' + urlsplit(continued).query)
        self.assertTrue(success)
        self.assertIn('Synthetic episode 202', info.details[-1][0])
        success, listing = self.invoke('?' + urlsplit(seasons).query)
        self.assertTrue(success)
        episodes = listing.rows[0][0]
        success, listing = self.invoke('?' + urlsplit(episodes).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['episode'] for _, item, _ in listing.rows], [1, 2, 3])
        self.assertIn('Container.Update(' + views['selected_continue'][0] + ')',
                      dict(listing.rows[0][1].actions).values())
        # The show is still selected but the pause no longer exists.
        state['paused'] = False
        for saved in (continued, seasons, episodes):
            success, stale = self.invoke('?' + urlsplit(saved).query)
            self.assertFalse(success)
            self.assertEqual(stale.rows, [])
            self.assertNotIn('Synthetic episode 202', str(stale.details))
        success, empty = self.invoke('?' + urlsplit(views['selected_continue'][0]).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends, [(True, False)])

    def test_selected_episode_direct_page_fails_on_late_history_error_and_recovers(self):
        # One future episode per show, leaving 21 aired unwatched episodes.
        state = self.next_fixture(second_show_episodes=21)
        target, page = self.selected_episode_views()['selected_unwatched']
        start = len(self.service.requests)
        state['failed'] = True
        success, failed = self.invoke('?' + urlsplit(page).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        self.assertEqual([urlsplit(req[2]).path for req in self.service.requests[start:] if '/progress/' in req[2]],
                         ['/shows/20/progress/watched', '/shows/30/progress/watched'])
        state['failed'] = False
        success, recovered = self.invoke('?' + urlsplit(page).query)
        self.assertTrue(success)
        self.assertEqual(len(recovered.rows), 21)
        following, next_item, folder = recovered.rows[-1]
        self.assertTrue(folder)
        self.assertEqual(next_item.label, 'Next page')
        success, last = self.invoke('?' + urlsplit(following).query)
        self.assertTrue(success)
        self.assertEqual(last.rows[0][0], page)
        self.assertEqual(last.rows[1][1].tag.values['ids'][0]['trakt'], '202')
        success, widget = self.invoke('?' + urlsplit(target).query)
        self.assertTrue(success)
        self.assertEqual(len(widget.rows), 21)
        self.assertEqual([row[0] for row in recovered.rows[:-1] + last.rows[1:]],
                         [row[0] for row in widget.rows])
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[start:]))

    def test_selected_next_widget_reopens_deduplicates_and_orders_current_episodes(self):
        state = self.next_fixture()
        start = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(target for target, _, _ in menu.rows if 'route=trakt_next_sources' in target)
        success, sources = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 1)
        self.assertTrue(all(request[2] == '/users/settings' for request in self.service.requests[start:]))
        feed = sources.rows[0][0]
        route, params = routes.parse(urlsplit(feed).query)
        self.assertEqual(route, 'trakt_next')
        self.assertEqual(set(params), {'ref'})
        self.assertRegex(params['ref'], r'^[a-f0-9]{64}$')
        for _ in range(2):
            before = len(self.service.requests)
            success, episodes = self.invoke('?' + urlsplit(feed).query)
            self.assertTrue(success)
            self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in episodes.rows], ['301', '202'])
            self.assertEqual(episodes.rows[0][1].label, 'Synthetic show 30 — S1E1 — Synthetic episode 301')
            self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [1, 2])
            self.assertTrue(all(not folder and item.tag.values['type'] == 'episode'
                                for _, item, folder in episodes.rows))
            paths = [request[2] for request in self.service.requests[before:]]
            self.assertEqual(paths.count('/shows/20/seasons?extended=full'), 1)
            self.assertEqual(sum(path.startswith('/sync/playback?') for path in paths), 1)
            self.assertFalse(any(event[0] in {'confirm', 'open'} for event in episodes.events))
        detail = episodes.rows[1][0]
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_next_details')
        self.assertEqual(set(params), {'ref', 'item'})
        self.assertRegex(params['item'], r'^[a-f0-9]{64}$')
        success, screen = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Synthetic episode 202', screen.details[-1][0])
        self.assertIn('Metadata only', screen.details[-1][1])
        self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        state['paused'] = True
        success, episodes = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in episodes.rows], ['202', '301'])
        self.assertEqual(self.invoke('?route=trakt_next_sources')[1].rows[0][0], feed)
        state['failed'] = True
        success, failed = self.invoke('?' + urlsplit(feed).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends[-1], (False, False))
        state.update(failed=False, remove=True)
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, remaining = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual(len(remaining.rows), 1)
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_episode_feeds_browse_the_source_show_with_private_scoped_routes(self):
        state = self.next_fixture()
        state['paused'] = True
        state['calendar'] = True
        original = self.service.respond
        calendar_path = '/calendars/my/shows/2026-11-14/7?extended=full'
        def respond(host, method, path, body, headers):
            if path == '/shows/20/seasons/1?extended=full':
                status, rows = original(host, method, path, body, headers)
                rows[2]['first_aired'] = '2026-11-15T18:00:00Z'
                return status, rows
            if path == '/shows/20/seasons/1/episodes/2?extended=full':
                return 200, {'season': 1, 'number': 2, 'ids': {'trakt': 202},
                    'title': 'Synthetic episode 202', 'first_aired': '2020-01-01T00:00:00Z'}
            if path == calendar_path:
                return 200, ([{'first_aired': '2026-11-15T18:00:00Z',
                    'show': {'ids': {'trakt': 20}, 'title': 'Synthetic show 20'},
                    'episode': {'ids': {'trakt': 203}, 'title': 'Synthetic episode 203',
                        'season': 1, 'number': 3, 'first_aired': '2026-11-15T18:00:00Z'}}]
                    if state['calendar'] else [])
            return original(host, method, path, body, headers)
        self.service.respond = respond
        captured = []
        with patch('resources.lib.trakt_library.trakt_views._now',
                   return_value=datetime(2026, 11, 14, 12, tzinfo=timezone.utc)):
            for feed in ('continue', 'next', 'calendar', 'calendar_selected'):
                with self.subTest(feed=feed):
                    start = len(self.service.requests)
                    family = 'calendar' if feed == 'calendar_selected' else feed
                    success, sources = self.invoke('?route=trakt_' + family + '_sources')
                    self.assertTrue(success)
                    feed_target = sources.rows[1 if feed == 'calendar_selected' else 0][0]
                    success, listing = self.invoke('?' + urlsplit(feed_target).query)
                    self.assertTrue(success)
                    source = next(row for row in listing.rows
                                  if row[1].tag.values['ids'][0]['tvshow.trakt'] == '20')
                    self.assertFalse(source[2])
                    self.assertEqual(routes.parse(urlsplit(source[0]).query)[0],
                                     'trakt_' + family + '_details')
                    command = next(command for label, command in source[1].actions
                                   if label == 'Browse seasons (reads Trakt history)')
                    season_target = command[len('Container.Update('):-1]
                    route, scope = routes.parse(urlsplit(season_target).query)
                    self.assertEqual(route, 'trakt_feed_seasons')
                    self.assertEqual(set(scope), {'feed', 'ref', 'item'})
                    self.assertEqual(scope['feed'], feed)
                    self.assertTrue(all(len(scope[field]) == 64 for field in ('ref', 'item')))
                    self.assertNotIn('Synthetic', season_target)
                    success, seasons = self.invoke('?' + urlsplit(season_target).query)
                    self.assertTrue(success)
                    self.assertEqual([item.label for _, item, _ in seasons.rows], ['Season 1'])
                    self.assertEqual(seasons.rows[0][1].tag.values['ids'][0]['tvshow.trakt'], '20')
                    episode_target = seasons.rows[0][0]
                    self.assertEqual(routes.parse(urlsplit(episode_target).query),
                                     ('trakt_feed_episodes', dict(scope, season=1)))
                    success, episodes = self.invoke('?' + urlsplit(episode_target).query)
                    self.assertTrue(success)
                    self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [1, 2, 3])
                    self.assertTrue(all(item.tag.values['ids'][0]['tvshow.trakt'] == '20'
                                        and not folder for _, item, folder in episodes.rows))
                    back = {'continue': 'Open Continue watching', 'next': 'Open Next aired',
                            'calendar': 'Open personal calendar',
                            'calendar_selected': 'Open Personal calendar — selected shows only'}[feed]
                    self.assertIn((back, 'Container.Update(' + feed_target + ')'), episodes.rows[0][1].actions)
                    command = next(command for label, command in episodes.rows[0][1].actions
                                   if label == 'Aired unwatched episodes in this season')
                    filtered = command[len('Container.Update('):-1]
                    success, episodes = self.invoke('?' + urlsplit(filtered).query)
                    self.assertTrue(success)
                    self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [2])
                    detail = episodes.rows[0][0]
                    self.assertEqual(routes.parse(urlsplit(detail).query),
                        ('trakt_feed_episode_details', dict(scope, season=1, episode=2)))
                    success, details = self.invoke('?' + urlsplit(detail).query)
                    self.assertTrue(success)
                    self.assertIn('Synthetic episode 202', details.details[-1][0])
                    self.assertIn('Metadata only', details.details[-1][1])
                    self.assertEqual(details.ends, [])
                    reads = self.service.requests[start:]
                    self.assertTrue(all(request[1] == 'GET' for request in reads))
                    if feed in {'continue', 'calendar'}:
                        self.assertFalse(any('/lists' in request[2] for request in reads))
                    self.assertFalse(any('/shows/202/' in request[2] or '/shows/203/' in request[2]
                                         for request in reads))
                    captured.append((season_target, detail))
            # Saved links remain scoped to current feed membership, not just a show ID.
            state.update(paused=False, calendar=False, remove=True)
            for season_target, detail in captured:
                success, seasons = self.invoke('?' + urlsplit(season_target).query)
                self.assertFalse(success)
                self.assertEqual(seasons.rows, [])
                self.assertEqual(seasons.ends[-1], (False, False))
                success, details = self.invoke('?' + urlsplit(detail).query)
                self.assertFalse(success)
                self.assertEqual(details.rows, [])
                self.assertEqual(details.ends, [])
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        for season_target, detail in captured:
            self.assertFalse(self.invoke('?' + urlsplit(season_target).query)[0])
            self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_selected_next_rechecks_saved_selection_and_account_before_old_details(self):
        self.next_fixture()
        success, sources = self.invoke('?route=trakt_next_sources')
        self.assertTrue(success)
        feed = sources.rows[0][0]
        success, episodes = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        detail = episodes.rows[0][0]
        with patch.object(VideoScreen, 'multiselect', return_value=[]):
            self.assertTrue(self.invoke('?action=choose')[0])
        start = len(self.service.requests)
        success, empty = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends[-1], (True, False))
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertFalse(any(request[2].startswith(('/shows/', '/sync/playback'))
                             for request in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        self.service.account = 'b'
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertNotEqual(self.invoke('?route=trakt_next_sources')[1].rows[0][0], feed)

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

    def test_movie_discovery_contexts_reopen_preserve_order_and_recheck_details(self):
        state, listing = self.discovery_fixture()
        start = len(self.service.requests)
        targets = []
        for mode, label in [('search', 'Search this title (Trakt)'),
                            ('related', 'Find related movies (Trakt)')]:
            target = self.discovery_action(listing, 'movie', label)
            targets.append(target)
            self.assertEqual(routes.parse(urlsplit(target).query)[1]['mode'], mode)
            for _ in range(2):
                success, results = self.invoke('?' + urlsplit(target).query)
                self.assertTrue(success)
                self.assertEqual([item.label for _, item, _ in results.rows],
                                 ['Zulu synthetic result', 'Alpha synthetic result'])
                self.assertTrue(all(not folder for _, _, folder in results.rows))
                self.assertTrue(all('playcount' not in item.tag.values for _, item, _ in results.rows))
            detail = results.rows[0][0]
            route, params = routes.parse(urlsplit(detail).query)
            self.assertEqual(route, 'trakt_discovery_details')
            self.assertEqual(set(params), {'ref', 'item', 'mode', 'result'})
            self.assertNotIn('Synthetic', detail)
            self.assertNotIn('query=', detail)
            for field in ('ref', 'item', 'result'):
                self.assertRegex(params[field], r'^[a-f0-9]{64}$')
            success, screen = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertIn('Zulu synthetic result', screen.details[-1][0])
            self.assertIn('Metadata only', screen.details[-1][1])
            self.assertIn('unknown', screen.details[-1][1])
            self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
            state['result'] = 'empty'
            self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
            success, empty = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            self.assertEqual(empty.rows, [])
            self.assertEqual(empty.ends[-1], (True, False))
            state['result'] = 'failed'
            success, failed = self.invoke('?' + urlsplit(target).query)
            self.assertFalse(success)
            self.assertEqual(failed.rows, [])
            self.assertEqual(failed.ends[-1], (False, False))
            state['result'] = 'content'
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/sync/' in request[2] or '/watched' in request[2]
                             for request in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        for target in targets:
            self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_show_title_search_is_metadata_only_and_deselection_invalidates_results(self):
        _, listing = self.discovery_fixture()
        show = next(item for _, item, _ in listing.rows if item.tag.values['type'] == 'tvshow')
        self.assertNotIn('Find related movies (Trakt)', [label for label, _ in show.actions])
        target = self.discovery_action(listing, 'show', 'Search this title (Trakt)')
        success, results = self.invoke('?' + urlsplit(target).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['type'] for _, item, _ in results.rows], ['tvshow', 'tvshow'])
        self.assertTrue(all(not folder for _, _, folder in results.rows))
        detail = results.rows[0][0]
        self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
        discovery_route, params = routes.parse(urlsplit(target).query)
        invalid = routes.url(discovery_route, addon_id=video.ADDON_ID,
                             **dict(params, mode='related'))
        before_related = len([request for request in self.service.requests if '/related' in request[2]])
        self.assertFalse(self.invoke('?' + urlsplit(invalid).query)[0])
        self.assertEqual(len([request for request in self.service.requests if '/related' in request[2]]), before_related)
        with patch.object(VideoScreen, 'multiselect', return_value=[]):
            self.assertTrue(self.invoke('?action=choose')[0])
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertFalse(any('/search/' in request[2] or '/related' in request[2]
                             for request in self.service.requests[before:]))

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

    def test_discovered_show_browses_its_own_seasons_and_filtered_episodes(self):
        state, season_target, primary_detail = self.discovery_series_fixture()
        start = len(self.service.requests)
        self.assertTrue(self.invoke('?' + urlsplit(primary_detail).query)[0])
        self.assertFalse(any('/shows/' in row[2] for row in self.service.requests[start:]))
        for _ in range(2):
            success, seasons = self.invoke('?' + urlsplit(season_target).query)
            self.assertTrue(success)
            self.assertEqual([item.label for _, item, _ in seasons.rows], ['Season 1', 'Season 2'])
            self.assertTrue(all(item.tag.values['ids'][0]['tvshow.trakt'] == '31'
                                and item.tag.values['show_title'] == 'Alpha synthetic result'
                                for _, item, _ in seasons.rows))
        episodes_target = seasons.rows[0][0]
        route, scope = routes.parse(urlsplit(episodes_target).query)
        self.assertEqual(route, 'trakt_discovery_episodes')
        self.assertEqual(set(scope), {'ref', 'item', 'mode', 'result', 'season'})
        self.assertEqual(scope['season'], 1)
        self.assertNotEqual(scope['item'], scope['result'])
        self.assertTrue(all(len(scope[field]) == 64 for field in ('ref', 'item', 'result')))
        success, episodes = self.invoke('?' + urlsplit(episodes_target).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [1, 2, 3])
        self.assertTrue(all(item.tag.values['ids'][0]['tvshow.trakt'] == '31'
                            and not folder for _, item, folder in episodes.rows))
        command = next(command for label, command in episodes.rows[0][1].actions
                       if label == 'Aired unwatched episodes in this season')
        filtered_target = command[len('Container.Update('):-1]
        self.assertEqual(routes.parse(urlsplit(filtered_target).query)[0], 'trakt_discovery_episodes')
        self.assertEqual(len(parse_qs(urlsplit(filtered_target).query)), 7)
        success, filtered = self.invoke('?' + urlsplit(filtered_target).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['episode'] for _, item, _ in filtered.rows], [2])
        detail = filtered.rows[0][0]
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_discovery_episode_details')
        self.assertNotIn('filter', params)
        self.assertEqual(params['episode'], 2)
        self.assertEqual(len(parse_qs(urlsplit(detail).query)), 7)
        success, screen = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Discovered episode 2', screen.details[-1][0])
        self.assertIn('Metadata only', screen.details[-1][1])
        self.assertEqual(screen.ends, [])
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/shows/20/' in request[2] for request in self.service.requests[start:]))
        self.assertIn('/shows/31/seasons/1?extended=full', [row[2] for row in self.service.requests[start:]])
        state['corrupt'] = True
        success, invalid = self.invoke('?' + urlsplit(filtered_target).query)
        self.assertFalse(success)
        self.assertEqual(invalid.rows, [])
        self.assertEqual(invalid.ends[-1], (False, False))

    def test_discovered_series_revalidates_result_season_episode_and_disconnect(self):
        state, seasons, _ = self.discovery_series_fixture()
        success, rows = self.invoke('?' + urlsplit(seasons).query)
        self.assertTrue(success)
        episodes = rows.rows[0][0]
        success, rows = self.invoke('?' + urlsplit(episodes).query)
        self.assertTrue(success)
        detail = next(target for target, item, _ in rows.rows if item.tag.values['episode'] == 2)
        state['remove_episode'] = True
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        state['remove_episode'] = False
        state['seasons'] = [2]
        success, removed = self.invoke('?' + urlsplit(episodes).query)
        self.assertFalse(success)
        self.assertEqual(removed.rows, [])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        state.update(seasons=[1, 2], result='empty')
        before = len(self.service.requests)
        for target in (seasons, episodes, detail):
            self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertFalse(any('/shows/31/' in request[2] for request in self.service.requests[before:]))
        state['result'] = 'content'
        original_item = VideoScreen.item
        def cancel_item(screen, label):
            item = original_item(screen, label)
            screen.abort = True
            return item
        with patch.object(VideoScreen, 'item', cancel_item):
            success, cancelled = self.invoke('?' + urlsplit(episodes).query)
        self.assertFalse(success)
        self.assertEqual(cancelled.rows, [])
        self.assertEqual(cancelled.ends[-1], (False, False))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        for target in (seasons, episodes, detail):
            self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def paged_fixture(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])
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

    def test_search_jump_to_last_match_uses_only_original_service_pages(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])
        before = len(self.service.requests)
        success, screen = self.invoke('?action=search_movies', search_text='Synthetic query',
                                      search_answers=[21, 5, 0, 2, 0, -1])
        self.assertTrue(success)
        self.assertEqual(screen.rows, [])
        self.assertIn('Discovery synthetic 100', str(screen.details))
        dialogs = [event for event in screen.events if event[0] == 'search_select']
        self.assertEqual(dialogs[1][2][-1], 'Page 6 — 101–101')
        self.assertEqual(dialogs[-1][2], dialogs[0][2])
        paths = [urlsplit(req[2]) for req in self.service.requests[before:]]
        self.assertEqual([parse_qs(path.query)['page'] for path in paths
                          if path.path == '/search/movie'], [['1'], ['2']])
        self.assertNotIn('Synthetic query', str(screen.events) + str(screen.details))

    def test_last_page_shortcut_rechecks_current_list_and_can_return_to_first(self):
        first = self.paged_fixture()
        success, screen = self.invoke('?' + urlsplit(first).query)
        self.assertTrue(success)
        command = dict(screen.rows[-1][1].actions)['Last page']
        last = command[len('Container.Update('):-1]
        self.assertEqual(urlsplit(last).netloc, video.ADDON_ID)
        success, screen = self.invoke('?' + urlsplit(last).query)
        self.assertTrue(success)
        self.assertEqual(self.paged_titles(screen)[0][1].label, 'Paged synthetic 100')
        self.assertEqual(dict(screen.rows[0][1].actions)['First page'], 'Container.Update(' + first + ')')
        self.service.list_rows.pop()
        success, missing = self.invoke('?' + urlsplit(last).query)
        self.assertFalse(success)
        self.assertEqual(missing.rows, [])
        self.assertEqual(missing.ends[-1], (False, False))

    def test_paged_saved_list_walks_all_titles_and_keeps_legacy_widget_complete(self):
        first = self.paged_fixture()
        start = len(self.service.requests)
        target, previous, seen = first, None, []
        for page in range(1, 7):
            success, screen = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            titles = self.paged_titles(screen)
            self.assertEqual(len(titles), 20 if page < 6 else 1)
            self.assertTrue(any('Page ' + str(page) + ' of 6' in event[1]
                                for event in screen.events if event[0] == 'category'))
            seen.extend(item.tag.values['ids'][0]['trakt'] for _, item, _ in titles)
            navigation = {item.label: url for url, item, _ in screen.rows
                          if routes.parse(urlsplit(url).query)[0] == 'trakt_list_page'}
            if previous is not None:
                self.assertEqual(navigation['Previous page'], previous)
                self.assertTrue(self.invoke('?' + urlsplit(previous).query)[0])
            if page == 2:
                self.assertEqual(routes.parse(urlsplit(titles[0][0]).query)[0], 'trakt_seasons')
                self.assertTrue(titles[0][2])
                show_target = titles[0][0]
            if page < 6:
                previous, target = target, navigation['Next page']
            else:
                self.assertNotIn('Next page', navigation)
        expected = [str(row[row['type']]['ids']['trakt']) for row in self.service.list_rows]
        self.assertEqual(seen, expected)
        self.assertEqual(len(set(seen)), 101)
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/sync/' in request[2] or '/watched/' in request[2]
                             for request in self.service.requests[start:]))
        success, seasons = self.invoke('?' + urlsplit(show_target).query)
        self.assertTrue(success)
        self.assertEqual(len(seasons.rows), 1)
        self.assertEqual(seasons.rows[0][1].label, 'Season 1')
        _, params = routes.parse(urlsplit(first).query)
        success, legacy = self.invoke('?' + urlsplit(routes.url(
            'trakt_list', addon_id=video.ADDON_ID, ref=params['ref'])).query)
        self.assertTrue(success)
        self.assertEqual(len(legacy.rows), 101)
        self.assertFalse(any(item.label in {'Previous page', 'Next page'} for _, item, _ in legacy.rows))
        self.service.list_rows = []
        success, removed_page = self.invoke('?' + urlsplit(target).query)
        self.assertFalse(success)
        self.assertEqual(removed_page.rows, [])
        self.assertEqual(removed_page.ends[-1], (False, False))
        success, empty = self.invoke('?' + urlsplit(first).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends[-1], (True, False))

    def test_paged_discovery_keeps_relevance_and_details_without_page_identity(self):
        first = self.paged_fixture()
        success, listing = self.invoke('?' + urlsplit(first).query)
        self.assertTrue(success)
        start = len(self.service.requests)
        for mode, label in [('search', 'Search this title (Trakt)'),
                            ('related', 'Find related movies (Trakt)')]:
            target = self.discovery_action(listing, 'movie', label)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_discovery_page')
            self.assertEqual(params['page'], 1)
            self.assertEqual(params['mode'], mode)
            success, results = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            titles = self.paged_titles(results)
            self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in titles],
                             [str(3100 - number) for number in range(20)])
            next_page = next(url for url, item, _ in results.rows if item.label == 'Next page')
            success, page_two = self.invoke('?' + urlsplit(next_page).query)
            self.assertTrue(success)
            titles = self.paged_titles(page_two)
            self.assertEqual([item.label for _, item, _ in titles],
                             ['Discovery synthetic ' + str(number).zfill(3) for number in range(20, 40)])
            detail = titles[0][0]
            route, detail_params = routes.parse(urlsplit(detail).query)
            self.assertEqual(route, 'trakt_discovery_details')
            self.assertNotIn('page', detail_params)
            self.assertTrue(all(not folder for _, _, folder in titles))
            self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
            self.assertNotIn('synthetic', detail)
            self.assertNotIn('query=', detail)
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/sync/' in request[2] or '/watched/' in request[2]
                             for request in self.service.requests[start:]))

    def test_paged_failures_cancellation_filter_and_old_selection_fail_closed(self):
        first = self.paged_fixture()
        self.service.fail_later_page = True
        success, failed = self.invoke('?' + urlsplit(first).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends[-1], (False, False))
        self.service.fail_later_page = False
        original_item = VideoScreen.item
        def cancel_item(screen, label):
            item = original_item(screen, label)
            screen.abort = True
            return item
        with patch.object(VideoScreen, 'item', cancel_item):
            success, cancelled = self.invoke('?' + urlsplit(first).query)
        self.assertFalse(success)
        self.assertEqual(cancelled.rows, [])
        self.assertEqual(cancelled.ends[-1], (False, False))
        _, params = routes.parse(urlsplit(first).query)
        filtered = routes.url('trakt_list_page', addon_id=video.ADDON_ID,
                              **dict(params, page=5, filter='all'))
        success, movies = self.invoke('?' + urlsplit(filtered).query)
        self.assertTrue(success)
        titles = self.paged_titles(movies)
        self.assertEqual(len(titles), 20)
        self.assertTrue(all(item.tag.values['type'] == 'movie' for _, item, _ in titles))
        self.assertTrue(all(routes.parse(urlsplit(url).query)[1]['filter'] == 'all'
                            for url, _, _ in movies.rows))
        detail = titles[0][0]
        self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
        with patch.object(VideoScreen, 'multiselect', return_value=[]):
            self.assertTrue(self.invoke('?action=choose')[0])
        self.assertFalse(self.invoke('?' + urlsplit(first).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(first).query)[0])
        self.assertEqual(len(self.service.requests), before)
        self.service.account = 'b'
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])
        self.assertFalse(self.invoke('?' + urlsplit(first).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, new_sources = self.invoke('?route=trakt_browse_sources')
        self.assertTrue(success)
        self.assertNotEqual(new_sources.rows[0][0], first)

    def combined_movie_views(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertTrue(self.invoke('?action=choose')[0])
        start = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(url for url, item, folder in menu.rows
                      if folder and item.label == 'Movies across selected lists (reads Trakt history)')
        self.assertEqual(urlsplit(source).netloc, video.ADDON_ID)
        self.assertEqual(routes.parse(urlsplit(source).query), ('trakt_combined_sources', {}))
        success, choices = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        views, pages = {}, {}
        refs = set()
        for target, item, folder in choices.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_combined_movies')
            self.assertEqual(set(params), {'ref', 'filter'})
            self.assertRegex(params['ref'], r'^[a-f0-9]{64}$')
            refs.add(params['ref'])
            views[params['filter']] = '?' + urlsplit(target).query
            command = dict(item.actions)['Open paged list']
            page = command[len('Container.Update('):-1]
            self.assertEqual(urlsplit(page).netloc, video.ADDON_ID)
            self.assertEqual(routes.parse(urlsplit(page).query), ('trakt_combined_page', dict(params, page=1)))
            pages[params['filter']] = page
        self.assertEqual(set(views), {'all', 'unwatched', 'released_unwatched', 'unfinished', 'upcoming',
                                      'watched', 'released_no_pause', 'undated_unwatched'})
        self.assertEqual(len(refs), 1)
        self.assertTrue(all(request[2] == '/users/settings' for request in self.service.requests[start:]))
        return views, pages

    def test_compare_movies_preserves_all_widget_filters_and_reads_history_once(self):
        views, _ = self.combined_movie_views()
        entries = [{'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': f'[B]Movie {ident}',
                                                'released': date}}
                   for ident, date in enumerate(('2019-01-01', '2021-01-01', '2020-01-01', None, '2099-01-01'), 1)]
        entries.append({'type': 'person', 'person': {'ids': {'trakt': 12}}})

        def respond(host, method, path):
            if '/items?' in path:
                return 200, entries
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'movie', 'movie': {'ids': {'trakt': ident}},
                              'progress': 42, 'paused_at': '2022-01-01T00:00:00Z'} for ident in (1, 2)]
            if path == '/users/me/watched/movies':
                return 200, [{'movie': {'ids': {'trakt': 1}}, 'plays': 1}]
        self.service.hook = respond
        expected = []
        for target in views.values():
            ok, widget = self.invoke(target)
            self.assertTrue(ok)
            expected.append(tuple(item.label for _, item, _ in widget.rows))
        self.assertEqual([len(group) for group in expected], [5, 4, 2, 1, 1, 1, 1, 1])
        start = len(self.service.requests)
        answers = [index for group in range(8) for index in (group, 0, -1)] + [-1]
        ok, screen = self.invoke('?action=compare_movies', search_answers=answers)
        self.assertTrue(ok)
        paths = ('/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100',
                 '/users/me/lists/1/items?extended=full&page=1&limit=100',
                 '/users/synthetic-owner/lists/2/items?extended=full&page=1&limit=100',
                 '/sync/playback?page=1&limit=100', '/users/me/watched/movies')
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', path, None) for path in paths])
        self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
        picks = [e for e in screen.events if e[0] == 'search_select']
        self.assertIn('unsupported entries skipped', picks[0][1])
        self.assertEqual(picks[0][2], tuple(f'{name} ({len(rows)})'
                                           for name, rows in zip(routes.MOVIE_FILTERS.values(), expected, strict=True)))
        self.assertEqual([e[2] for e in picks[1::3]], expected)
        self.assertEqual([e[-1] for e in picks[3::3]], list(range(8)))
        _, _, _, paused, upcoming, watched, unpaused, undated = [' '.join(pair) for pair in screen.details]
        self.assertIn('Unfinished progress: 42%', paused)
        self.assertIn('Upcoming 2099-01-01 UTC', upcoming)
        self.assertIn('Watch status: watched', watched)
        self.assertIn('(B)Movie 3', unpaused)
        self.assertIn('Released 2020-01-01 UTC', unpaused)
        self.assertIn('Date unknown', undated)
        self.assertIn('Watch status: unwatched', undated)
        self.assertNotIn('Unfinished progress', watched + unpaused + undated)
        self.assertNotRegex(repr(screen.details), r'plugin://|synthetic-owner|\[B\]|[a-f0-9]{64}')
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Movie 3', path.read_bytes())

    def test_compare_movies_jumps_to_last_page_and_back_without_rereads(self):
        self.service = PagedFramedService(self)
        views, _ = self.combined_movie_views()
        start = len(self.service.requests)
        ok, widget = self.invoke(views['all'])
        self.assertTrue(ok)
        reads = self.service.requests[start:]
        titles = tuple(item.label for _, item, _ in widget.rows)
        self.assertEqual(len(titles), 100)
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=compare_movies', search_answers=[0, 21, 4, 19, 20, 21, -1, 5, -1])
        self.assertTrue(ok)
        self.assertEqual(self.service.requests[start:], reads)
        _, first, jump, last, back, previous, again, groups, after_empty = [
            e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(first[2], titles[:20] + ('Next page', 'Go to page…'))
        self.assertEqual(jump[2][-1], 'Page 5 — 81–100')
        self.assertEqual(last[2], titles[-20:] + ('Previous page', 'Go to page…'))
        self.assertEqual(back[2:], (last[2], 19))
        self.assertEqual(previous[2][:20], titles[60:80])
        self.assertEqual(again[2], last[2])
        self.assertEqual(after_empty[2:], (groups[2], 5))
        self.assertIn(titles[-1], ' '.join(screen.details[0]))
        self.assertIn('No movies in this group', screen.details[1][1])

    def test_compare_movies_invalid_jump_and_stale_selection_stop_before_page_or_details(self):
        self.service = PagedFramedService(self)
        self.combined_movie_views()
        for answers, change in (([0, 21, True], None), ([0, 21, 5], None),
                                ([0, 21, 4], 'choose'), ([0, 1], 'disconnect')):
            def interrupt(screen):
                if sum(e[0] == 'search_select' for e in screen.events) == len(answers) and change:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
            ok, screen = self.invoke('?action=compare_movies', search_answers=answers, on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual(sum(e[0] == 'search_select' for e in screen.events), len(answers))
            self.assertNotIn('Paged synthetic', repr(screen.details))
            if change:
                self.assertIn('changed', screen.details[0][1])

    def test_compare_movies_failed_or_cancelled_history_hides_all_counts(self):
        self.combined_movie_views()
        for cancel in (False, True):
            def configure(screen):
                def interrupt(host, method, path):
                    if path == '/users/me/watched/movies':
                        screen.cancel = cancel
                        return (200, []) if cancel else (503, {'message': 'private failure'})
                self.service.hook = interrupt
            ok, screen = self.invoke('?action=compare_movies', setup_screen=configure)
            self.assertFalse(ok)
            self.assertEqual(self.service.requests[-1][2], '/users/me/watched/movies')
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertFalse(any(e[0] == 'search_select' for e in screen.events))
            self.assertEqual(bool(screen.details), not cancel)
            self.assertNotRegex(repr(screen.details), r'Synthetic movie|private failure|Unwatched movies')

    def test_progress_filters_match_on_single_and_combined_pages_and_recheck_details(self):
        views, pages = self.combined_movie_views()
        _, sources = self.invoke('?route=trakt_movie_sources')
        _, choices = self.invoke('?' + urlsplit(sources.rows[0][0]).query)
        single = {routes.parse(urlsplit(url).query)[1]['filter']: (url, item) for url, item, _ in choices.rows}
        watched, pauses = [1], []
        entries = [{'type': 'movie', 'movie': {'ids': {'trakt': i}, 'title': f'Movie {i}',
                                                'released': None if i == 3 else '2020-01-01'}}
                   for i in (1, 2, 3)]
        def respond(host, method, path):
            if '/items?' in path:
                return 200, entries
            if path.startswith('/sync/playback?'):
                return 200, pauses
            if path == '/users/me/watched/movies':
                return 200, [{'movie': {'ids': {'trakt': ident}}, 'plays': 1} for ident in watched]
        self.service.hook = respond
        start = len(self.service.requests)
        saved = []
        for mode, ident in [('watched', 1), ('released_no_pause', 2), ('undated_unwatched', 3)]:
            url, item = single[mode]
            page = dict(item.actions)['Open paged list'][len('Container.Update('):-1]
            for scope in [(url, page), (views[mode], pages[mode])]:
                links = []
                for target in scope:
                    success, movies = self.invoke('?' + urlsplit(target).query)
                    self.assertTrue(success)
                    [(detail, tile, folder)] = movies.rows
                    self.assertFalse(folder)
                    self.assertEqual(tile.label, f'Movie {ident}')
                    self.assertEqual(tile.tag.values['playcount'], int(ident == 1))
                    self.assertEqual(routes.parse(urlsplit(detail).query)[1]['filter'], mode)
                    links.append(detail)
                self.assertEqual(links[0], links[1])
                saved.append(links[0])
                self.assertTrue(self.invoke('?' + urlsplit(links[0]).query)[0])
        watched.clear()
        pauses.append({'type': 'movie', 'movie': {'ids': {'trakt': 2}}, 'progress': 40,
                       'paused_at': '2021-01-01T00:00:00Z'})
        entries[2]['movie']['released'] = '2020-01-01'
        for detail in saved:
            success, screen = self.invoke('?' + urlsplit(detail).query)
            self.assertFalse(success)
            self.assertNotIn('Movie ', repr(screen.details))
        self.assertTrue(all(method == 'GET' for _, method, _, _ in self.service.requests[start:]))

    def test_combined_movies_share_one_history_read_and_recheck_saved_details(self):
        views, _ = self.combined_movie_views()
        watched = [10]
        def respond(host, method, path):
            if path.startswith('/users/synthetic-owner/lists/2/items?'):
                return 200, [{'type': 'movie', 'movie': {'ids': {'trakt': 10}, 'title': 'Synthetic movie'}},
                             {'type': 'movie', 'movie': {'ids': {'trakt': 12}, 'title': 'Liked only',
                                                        'released': '2020-01-01'}}]
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'movie', 'movie': {'ids': {'trakt': 12}}, 'progress': 42,
                              'paused_at': '2021-05-01T00:00:00Z'}]
            if path == '/users/me/watched/movies':
                return 200, [{'movie': {'ids': {'trakt': ident}}, 'plays': 1} for ident in watched]
            return None
        self.service.hook = respond
        start = len(self.service.requests)
        success, movies = self.invoke(views['all'])
        self.assertTrue(success)
        paths = [urlsplit(req[2]).path for req in self.service.requests[start:]]
        for path in ('/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items',
                     '/sync/playback', '/users/me/watched/movies'):
            self.assertEqual(paths.count(path), 1)
        self.assertEqual([(item.tag.values['ids'][0]['trakt'], item.tag.values['playcount'], folder)
                          for _, item, folder in movies.rows], [('12', 0, False), ('10', 1, False)])
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in movies.events))
        success, unfinished = self.invoke(views['unfinished'])
        self.assertTrue(success)
        [(detail, item, _)] = unfinished.rows
        self.assertIn('42%', item.tag.values['plot'])
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_combined_details')
        self.assertEqual(params['filter'], 'unfinished')
        self.assertNotIn('Liked', detail)
        success, info = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('42%', info.details[-1][1])
        watched.append(12)
        success, stale = self.invoke('?' + urlsplit(detail).query)
        self.assertFalse(success)
        self.assertNotIn('Liked only', str(stale.details))
        success, empty = self.invoke(views['unfinished'])
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends, [(True, False)])
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[start:]))

    def test_combined_movie_page_requires_complete_lists_and_recovers_after_failure(self):
        self.service = PagedFramedService(self)
        views, pages = self.combined_movie_views()
        page = pages['released_unwatched']
        success, first = self.invoke('?' + urlsplit(page).query)
        self.assertTrue(success)
        self.assertEqual(len(first.rows), 21)
        success, movies = self.invoke(views['released_unwatched'])
        self.assertTrue(success)
        self.assertEqual(len(movies.rows), 100)
        command = dict(movies.rows[0][1].actions)['Open paged list']
        self.assertEqual(command, 'Container.Update(' + page + ')')
        self.service.fail_later_page = True
        before = len(self.service.requests)
        success, failed = self.invoke('?' + urlsplit(page).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        self.assertFalse(any('/watched/' in req[2] or '/sync/' in req[2]
                             for req in self.service.requests[before:]))
        self.service.fail_later_page = False
        self.service.elapsed += 120
        success, recovered = self.invoke('?' + urlsplit(page).query)
        self.assertTrue(success)
        self.assertEqual([url for url, _, _ in recovered.rows[:-1]],
                         [url for url, _, _ in movies.rows[:20]])
        self.assertEqual(recovered.rows[-1][1].label, 'Next page')

    def test_movie_progress_route_runs_in_own_video_profile_without_playback(self):
        self.invoke('?action=connect')
        self.invoke('?action=choose')
        original = self.service.respond
        def respond(host, method, path, body, headers):
            if path == '/users/me/watched/movies':
                return 200, []
            return original(host, method, path, body, headers)
        self.service.respond = respond
        start = len(self.service.requests)
        success, sources = self.invoke('?route=trakt_movie_sources')
        self.assertTrue(success)
        success, choices = self.invoke('?' + urlsplit(sources.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(choices.rows), 8)
        self.assertFalse(any('/watched/' in row[2] or '/sync/playback' in row[2]
                             for row in self.service.requests[start:]))
        success, movies = self.invoke('?' + urlsplit(choices.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(movies.rows), 1)
        self.assertEqual(movies.rows[0][1].tag.values['playcount'], 0)
        self.assertIn('filter=all', movies.rows[0][0])
        self.assertTrue(all(row[1] == 'GET' for row in self.service.requests[start:]))
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in movies.events))
        # A fresh invocation resolves the saved account-bound route, not an old in-memory result.
        self.assertTrue(self.invoke('?' + urlsplit(choices.rows[0][0]).query)[0])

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
sys.modules['xbmc'] = types.SimpleNamespace(Monitor=lambda: object())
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
sys.modules['xbmc'].Monitor = lambda: types.SimpleNamespace(abortRequested=lambda: False)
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
