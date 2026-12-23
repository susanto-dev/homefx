"""A saved skin URL crosses process boundaries without a live Kodi or Trakt account."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_development_test as builder

ADDON = 'plugin.video.homefx.development'
BASE = 'plugin://' + ADDON + '/'
CALENDAR = '/calendars/my/shows/2026-12-31/7?extended=full'
ENV = {'HOMEFX_TRAKT_ENVIRONMENT': 'Development', 'TRAKT_CLIENT_ID': 'synthetic-public',
       'TRAKT_REDIRECT_URI': 'urn:homefx:synthetic'}


class WidgetRestartTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        with ZipFile(builder.build(root / 'build', ENV, video=True)) as archive:
            archive.extractall(root)
        self.install = root / ADDON
        self.serial, self.elapsed, self.account = 0, 0, 'a'
        self.overlap = None
        self.pauses = None
        self.calendar = self.dashboard = False
        self.login()
        menu = self.directory(BASE + '?route=trakt_widget_menu')
        self.continue_sources = next(row['url'] for row in menu['rows'] if 'trakt_continue_sources' in row['url'])
        self.dashboard_sources = next(row['url'] for row in menu['rows'] if 'trakt_dashboard_sources' in row['url'])
        self.calendar_sources = next(row['url'] for row in menu['rows'] if 'trakt_calendar_sources' in row['url'])
        self.catalogue_sources = next(row['url'] for row in menu['rows']
                                      if row['label'] == 'Titles across selected lists')
        self.sources = next(row['url'] for row in menu['rows'] if row['label'] == 'Selected lists')
        self.saved = self.directory(self.sources)['rows'][0]['url']

    def invocation(self, target, fail=False, *, limit_path=None, choice=None, interrupt_refresh=False,
                   hold_refresh=False, hold_get=None):
        self.elapsed += 10
        options = dict(target=target, account=self.account, overlap=self.overlap,
                       interrupt_refresh=interrupt_refresh, hold_refresh=hold_refresh, hold_get=hold_get,
                       calendar=self.calendar, dashboard=self.dashboard, pauses=self.pauses, choice=choice,
                       serial=self.serial, elapsed=self.elapsed, fail=fail, limit_path=limit_path)
        return dict(args=[sys.executable, '-I', str(ROOT / 'tests/widget_restart_invocation.py'),
                          str(self.install)], text=True, capture_output=True,
                    timeout=40 if hold_refresh or hold_get else 20, input=json.dumps(options))

    def invoke(self, target, fail=False, *, limit_path=None, choice=None, interrupt_refresh=False):
        child = subprocess.run(**self.invocation(target, fail, limit_path=limit_path, choice=choice,
                                                interrupt_refresh=interrupt_refresh))
        if interrupt_refresh:
            self.assertEqual(child.returncode, 23, child.stderr)
            self.assertEqual((child.stdout, child.stderr), ('', ''))
            return
        result = self.read_result(child, target)
        self.serial = result['serial']
        return result

    def read_result(self, child, target):
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stderr, '')
        result = json.loads(child.stdout)
        for row in result['rows']:
            self.assertTrue(row['url'].startswith(BASE))
            self.assertNotRegex(str([row['url'], row['actions']]).lower(), r'synthetic|private|trakt-list|https:')
            self.assertTrue(all(command.startswith('Container.Update(' + BASE)
                                for command in row['actions'].values()))
        self.assertNotRegex(child.stdout, r'synthetic-(access|refresh|device|account|private)')
        if self.calendar or self.overlap or 'route' in parse_qs(urlsplit(target).query):
            allowed = {'/users/settings', '/users/me/lists', '/users/likes/lists', '/users/me/lists/1/items'}
            if self.overlap:
                allowed.add('/users/synthetic-owner/lists/2/items')
            if self.calendar:
                allowed.update({'/users/synthetic-owner/lists/2/items', urlsplit(CALENDAR).path})
            if self.pauses:
                allowed = {'/users/settings', '/sync/playback', '/movies/21', '/users/me/watched/movies',
                           '/shows/20/seasons/1/episodes/1', '/shows/20/progress/watched',
                           '/shows/20/seasons', '/shows/20/seasons/1'}
            if self.dashboard:
                allowed.update({'/users/synthetic-owner/lists/2/items', '/sync/playback'})
                for ident in (20, 30):
                    allowed.update(f'/shows/{ident}/{part}' for part in ('seasons', 'seasons/1', 'progress/watched'))
            for method, path in result['requests']:
                if method == 'POST' and not (self.calendar or self.dashboard or self.overlap):
                    self.assertEqual(path, '/oauth/token')
                else:
                    self.assertEqual(method, 'GET')
                    self.assertIn(urlsplit(path).path, allowed)
        return result

    def login(self):
        login = self.invoke(BASE + '?action=connect')
        self.assertIn('Connection: authorized.', str(login['details']))
        chosen = self.invoke(BASE + '?action=choose')
        self.assertIn('select', chosen['events'])

    def directory(self, target, *, success=True, fail=False, limit_path=None):
        result = self.invoke(target, fail, limit_path=limit_path)
        return self.assert_directory(result, success)

    def assert_directory(self, result, success):
        self.assertEqual(result['ends'], [[success, False]])
        self.assertEqual(result['details'], [])
        self.assertLessEqual(set(result['events']), {'category', 'content'})
        if not success:
            self.assertEqual(result['rows'], [])
        return result

    def test_saved_catalogue_and_containing_lists_recheck_membership_after_restart(self):
        self.overlap = 'initial'
        picker = self.directory(self.catalogue_sources)
        sources = {row['label']: row['url'] for row in picker['rows']}
        shared = sources['Shared (in 2 or more lists)']
        unique = sources['Only in one list']

        def action(row, name):
            return row['actions'][name][len('Container.Update('):-1]

        def labels(result):
            return [row['label'] for row in result['rows']]

        def item_reads(result):
            paths = (urlsplit(path).path for _, path in result['requests'])
            return [path for path in paths if path.endswith('/items')]

        personal_items = '/users/me/lists/1/items'
        both = [personal_items, '/users/synthetic-owner/lists/2/items']
        movie, = self.directory(shared)['rows']
        self.assertEqual(movie['label'], 'Private movie 20')
        self.assertEqual(self.invoke(movie['url'])['details'][0][0], movie['label'])
        self.assertCountEqual(labels(self.directory(unique)), ['Private show 20', 'Private movie 30'])
        containing = action(movie, 'Show containing lists')
        folders = self.directory(containing)
        self.assertEqual(labels(folders), ['1. Personal — Private pair', '2. Liked — Private pair'])
        personal, liked = folders['rows']
        self.assertTrue(personal['folder'] and liked['folder'])
        self.assertNotEqual(personal['url'], liked['url'])
        self.assertEqual(labels(self.directory(personal['url'])), ['Private movie 20', 'Private show 20'])
        liked_list = self.directory(liked['url'])
        self.assertEqual(labels(liked_list), ['Private movie 20', 'Private movie 30'])
        self.assertEqual(labels(self.directory(action(liked, 'Open paged list'))), labels(liked_list))
        back = action(liked, 'Return to catalogue')
        self.assertEqual(back, shared)

        # A failed second list must not make every title from the first look unique.
        failed = self.directory(unique, success=False, fail=True)
        self.assertEqual(item_reads(failed), both)
        # The liked list now contains show 20 instead of movie 20.
        self.overlap = 'changed'
        show, = self.directory(back)['rows']
        self.assertEqual(show['label'], 'Private show 20')
        self.assertNotEqual(show['url'], movie['url'])
        self.assertCountEqual(labels(self.directory(unique)), ['Private movie 20', 'Private movie 30'])
        stale = self.invoke(movie['url'])
        self.assertIn('unavailable', str(stale['details']))
        self.assertNotIn('Private', str(stale['details']))
        self.assertEqual(item_reads(self.directory(containing, success=False)), both)

        self.assertIn('select', self.invoke(BASE + '?action=choose', choice=[0])['events'])
        empty = self.directory(shared)
        self.assertEqual(empty['rows'], [])
        self.assertEqual(item_reads(empty), [personal_items])
        self.assertEqual(item_reads(self.directory(liked['url'], success=False)), [])
        self.assertEqual(labels(self.directory(unique)), ['Private movie 20', 'Private show 20'])

    def test_continue_rows_survive_rotation_but_expired_episode_links_stop_at_pauses(self):
        self.pauses = 'both'
        picker = self.directory(self.continue_sources)
        self.assertEqual(picker['requests'], [['GET', '/users/settings']])
        mixed, movies, episodes = [row['url'] for row in picker['rows']]
        self.assertNotIn('feed=', mixed)
        self.assertIn('feed=continue_movies', movies)
        self.assertIn('feed=continue_episodes', episodes)
        common = ['/users/settings', '/sync/playback']
        movie_reads = ['/movies/21', '/users/me/watched/movies']
        episode_reads = ['/shows/20/seasons/1/episodes/1', '/shows/20/progress/watched']

        def check_reads(result, expected):
            self.assertCountEqual([urlsplit(path).path for _, path in result['requests']], expected)
            return result['rows']

        both = check_reads(self.directory(mixed), common + movie_reads + episode_reads)
        film, = check_reads(self.directory(movies), common + movie_reads)
        episode, = check_reads(self.directory(episodes), common + episode_reads)
        self.assertEqual([row['label'] for row in both], [episode['label'], film['label']])
        self.assertEqual(len({row['url'] for row in [*both, film, episode]}), 4)
        seasons = episode['actions']['Browse seasons (reads Trakt history)'][len('Container.Update('):-1]

        original = self.serial
        self.elapsed = 3580
        rotated = self.directory(episodes)
        self.assertEqual(rotated['requests'][0], ['POST', '/oauth/token'])
        self.assertEqual(self.serial, original + 1)
        self.assertEqual(check_reads(rotated, ['/oauth/token'] + common + episode_reads), [episode])
        self.assertEqual(check_reads(self.directory(mixed), common + movie_reads + episode_reads), both)
        reopened = self.directory(seasons)
        self.assertFalse(any('/movies' in path for _, path in reopened['requests']))
        season, = reopened['rows']
        self.assertIn('Container.Update(' + episodes + ')', season['actions'].values())

        self.pauses = 'movie'
        self.assertEqual(check_reads(self.directory(movies), common + movie_reads), [film])
        self.assertEqual(check_reads(self.directory(mixed), common + movie_reads), both[1:])
        self.assertEqual(check_reads(self.directory(episodes), common), [])
        stale = self.invoke(episode['url'])
        self.assertIn('unavailable', str(stale['details']))
        self.assertNotIn('Synthetic episode', str(stale['details']))
        check_reads(stale, common)
        check_reads(self.directory(seasons, success=False), common)
        self.assertEqual(self.serial, original + 1)

    def test_dashboard_nested_links_recheck_selection_and_account_after_restart(self):
        self.dashboard = True
        picker = self.directory(self.dashboard_sources)
        self.assertEqual(picker['requests'], [['GET', '/users/settings']])
        saved = next(row['url'] for row in picker['rows']
                     if parse_qs(urlsplit(row['url']).query)['feed'] == ['dashboard_all'])
        initial = self.directory(saved)
        self.assertEqual([row['ident'] for row in initial['rows']], ['20', '30'])
        self.assertIn('1/2 aired watched', initial['rows'][1]['label'])
        history = ['/shows/20/progress/watched', '/shows/30/progress/watched']

        def paths(result):
            return [urlsplit(path).path for _, path in result['requests']]

        # A late failure on the second show must withhold the entire directory.
        failed = self.directory(saved, success=False, fail=True)
        for result in (initial, failed):
            reads = paths(result)
            self.assertCountEqual([path for path in reads if path.endswith('/items')],
                                  ['/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items'])
            self.assertEqual([path for path in reads if path.endswith('/progress/watched')], history)
            self.assertEqual(reads.count('/sync/playback'), 1)
        self.assertEqual(self.directory(saved)['rows'], initial['rows'])
        show = initial['rows'][1]
        seasons = show['actions']['Browse seasons (reads Trakt history)'][len('Container.Update('):-1]
        season, = self.directory(seasons)['rows']
        self.assertEqual(season['actions']['Open show progress (All)'], 'Container.Update(' + saved + ')')
        episodes = self.directory(season['url'])
        self.assertEqual([row['ident'] for row in episodes['rows']], ['301', '302'])
        detail = episodes['rows'][1]['url']
        self.assertIn('Private episode a 302', str(self.invoke(detail)['details']))

        # Only the liked list contains show 30. Drop it and recheck the same URLs.
        self.assertIn('select', self.invoke(BASE + '?action=choose', choice=[0])['events'])
        self.assertEqual(self.directory(saved)['rows'], initial['rows'][:1])
        rejected = self.invoke(detail)
        self.assertIn('unavailable', str(rejected['details']))
        for stale in (self.directory(seasons, success=False), rejected):
            self.assertNotIn('/users/synthetic-owner/lists/2/items', paths(stale))
            self.assertFalse(any(path.startswith('/shows/30/') for path in paths(stale)))
            self.assertNotIn('Private episode', str(stale['details']))

        self.dashboard = False
        self.invoke(BASE + '?action=disconnect')
        self.account = 'b'
        self.login()
        self.dashboard = True
        rejected = self.invoke(detail)
        self.assertIn('unavailable', str(rejected['details']))
        for stale in (self.directory(saved, success=False), self.directory(season['url'], success=False), rejected):
            self.assertEqual(paths(stale), ['/users/settings'])
            self.assertNotIn('Private episode', str(stale['details']))

    def calendar_links(self):
        self.calendar = True
        picker = self.directory(self.calendar_sources)
        self.assertTrue(all(path == '/users/settings' for _, path in picker['requests']))
        personal, selected = [row['url'] for row in picker['rows']]
        self.assertNotIn('feed=', personal)
        self.assertIn('feed=calendar_selected', selected)
        return personal, selected

    def test_saved_calendars_reopen_and_recheck_membership_after_reselection(self):
        personal, selected = self.calendar_links()
        full = self.directory(personal)
        self.assertEqual([row['ident'] for row in full['rows']], ['21', '31', '41'])
        self.assertEqual(full['requests'], [['GET', '/users/settings'], ['GET', CALENDAR]])
        initial = self.directory(selected)
        self.assertEqual([row['ident'] for row in initial['rows']], ['21', '31'])
        self.assertEqual(self.directory(selected)['rows'], initial['rows'])
        removed = initial['rows'][0]
        self.assertIn('Private episode a 20', str(self.invoke(removed['url'])['details']))
        seasons = removed['actions']['Browse seasons (reads Trakt history)'][len('Container.Update('):-1]
        self.assertIn('select', self.invoke(BASE + '?action=choose', choice=[1])['events'])
        changed = self.directory(selected)
        self.assertEqual(changed['rows'], initial['rows'][1:])
        self.assertFalse(any('/lists/1/items' in path for _, path in changed['requests']))
        stale = self.invoke(removed['url'])
        self.assertIn('unavailable', str(stale['details']))
        self.assertNotIn('Private episode', str(stale['details']))
        self.assertIn(['GET', CALENDAR], self.directory(seasons, success=False)['requests'])
        self.assertEqual(self.directory(personal)['rows'], full['rows'])
        self.assertIn('Private episode a 20', str(self.invoke(full['rows'][0]['url'])['details']))

    def test_old_calendar_links_do_not_read_replacement_account_lists_or_schedule(self):
        personal, selected = self.calendar_links()
        old = [self.directory(url)['rows'][0] for url in (personal, selected)]
        self.calendar = False
        self.invoke(BASE + '?action=disconnect')
        self.account = 'b'
        self.login()
        fresh = self.calendar_links()
        for target, row, replacement in zip((personal, selected), old, fresh):
            self.assertNotEqual(target, replacement)
            stale = self.directory(target, success=False)
            detail = self.invoke(row['url'])
            self.assertIn('unavailable', str(detail['details']))
            seasons = row['actions']['Browse seasons (reads Trakt history)'][len('Container.Update('):-1]
            for result in (stale, detail, self.directory(seasons, success=False)):
                self.assertTrue(all(path == '/users/settings' for _, path in result['requests']))
                self.assertNotIn('Private episode', str(result['details']))
            self.assertIn('Private episode b 20', self.directory(replacement)['rows'][0]['label'])

    def test_saved_widget_reopens_after_refresh_and_recovers_from_late_page_failure(self):
        initial = self.directory(self.saved)
        self.assertEqual([row['ident'] for row in initial['rows']], [str(i) for i in range(10000, 10237)])
        self.assertTrue(all(not row['folder'] for row in initial['rows']))
        self.elapsed = 3580
        reopened = self.directory(self.saved)
        self.assertEqual(reopened['requests'].count(['POST', '/oauth/token']), 1)
        self.assertEqual(reopened['rows'], initial['rows'])
        failed = self.directory(self.saved, success=False, fail=True)
        self.assertEqual([parse_qs(urlsplit(path).query)['page'][0] for _, path in failed['requests']
                          if '/items?' in path], ['1', '2', '3'])
        recovered = self.directory(self.saved)
        self.assertEqual(recovered['rows'], initial['rows'])
        self.assertNotIn(['POST', '/oauth/token'], recovered['requests'])
        for path in (self.install.parent / 'profile').rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Private fixture', path.read_bytes())

    def assert_local_status(self, expected, wait=None):
        result = self.invoke(BASE + '?action=status')
        self.assertEqual(result['connections'], 0)
        self.assertEqual(result['requests'], [])
        self.assertEqual(result['rows'], [])
        self.assertEqual(result['ends'], [[False, False]])
        [(_, message)] = result['details']
        guidance = {
            'disconnected': 'Check the Kodi profile and Device / build information (no network).',
            'credentials stored': 'This does not verify your login.',
            'refresh in progress': 'Wait for the refresh to finish, then check status once more.',
            'login required': 'Stop here. Reopening the row cannot sign you in.',
        }
        self.assertTrue(message.startswith(f'Local status: {expected}. No network test was run.\n\n'))
        self.assertIn(guidance[expected], message)
        if wait is not None:
            self.assertIn(f'Local Trakt wait: {wait}.', message)
            self.assertEqual('check the original folder once' in message,
                             expected == 'credentials stored' and wait == 'none active')
        self.assertNotRegex(str(result['details']).lower(), r'synthetic|private|plugin://|https?://|special://')
        self.assertNotIn(str(self.install.parent), message)

    def test_changed_app_identity_cannot_use_or_disconnect_the_original_widget_profile(self):
        root = self.install.parent
        original = builder.build(root / 'build', ENV, video=True)
        rows = self.directory(self.saved)['rows']
        self.assertEqual(len(rows), 237)
        serial = self.serial
        for key in ('TRAKT_CLIENT_ID', 'TRAKT_REDIRECT_URI'):
            with self.subTest(key=key):
                # Replace only the add-on, leaving Kodi's profile in the same directory.
                changed = dict(ENV)
                changed[key] += '-other'
                with ZipFile(builder.build(root / key, changed, video=True)) as archive:
                    archive.extractall(root)
                self.assert_local_status('disconnected', 'no record')
                blocked = self.directory(self.saved, success=False)
                self.assertEqual(blocked['connections'], 0)
                self.assertEqual(blocked['requests'], [])
                disconnected = self.invoke(BASE + '?action=disconnect')
                self.assertIn('Connection: disconnected.', str(disconnected['details']))
                self.assertEqual(disconnected['connections'], 0)

                with ZipFile(original) as archive:
                    archive.extractall(root)
                self.assert_local_status('credentials stored')
                self.assertEqual(self.directory(self.saved)['rows'], rows)
                self.assertEqual(self.serial, serial)

    def test_shared_cooldown_spans_expiry_then_saved_widget_recovers_without_login(self):
        initial = self.directory(self.saved)
        self.assertEqual(len(initial['rows']), 237)
        original = self.serial

        # Each invocation advances ten seconds. The settings read at 3500
        # starts a 150-second cooldown while the access token is still usable.
        self.elapsed = 3490
        limited = self.directory(self.saved, success=False, limit_path='/users/settings')
        self.assertEqual(limited['requests'], [['GET', '/users/settings']])
        self.assertEqual(limited['connections'], 1)

        # One fresh process inside the refresh margin, one after actual expiry.
        # Neither may open a connection or extend the original cooldown.
        for elapsed, remaining in ((3580, 60), (3630, 10)):
            with self.subTest(elapsed=elapsed):
                self.elapsed = elapsed - 10
                blocked = self.directory(self.saved, success=False)
                self.assertEqual(blocked['connections'], 0)
                self.assertEqual(blocked['requests'], [])
                self.assertEqual(self.serial, original)
                # Status runs ten seconds after each blocked read.
                self.assert_local_status('credentials stored', f'{remaining} seconds remaining')

        recovered = self.directory(self.saved)
        self.assertEqual(self.elapsed, 3650)
        self.assertEqual(self.serial, original + 1)
        self.assertEqual(recovered['requests'], [['POST', '/oauth/token']] + initial['requests'])
        self.assertEqual(recovered['rows'], initial['rows'])
        self.assert_local_status('credentials stored', 'none active')
        reopened = self.directory(self.saved)
        self.assertEqual(reopened['requests'], initial['requests'])
        self.assertEqual(reopened['rows'], initial['rows'])

    def during_request(self, target, while_held, *, success, hold_refresh=False, hold_get=None):
        ready = self.install.parent / 'request.ready'
        release = self.install.parent / 'request.release'
        invocation = self.invocation(target, hold_refresh=hold_refresh, hold_get=hold_get)
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(subprocess.run, **invocation)
            try:
                while not ready.exists():
                    if first.done():
                        self.fail('Widget exited before the request barrier: ' + first.result().stderr)
                    wait([first], timeout=0.02)
                while_held()
                self.assertFalse(first.done())
            finally:
                release.touch()
            result = self.read_result(first.result(), target)
        return self.assert_directory(result, success)

    def during_refresh(self, while_held, *, success):
        self.elapsed = 3600
        rotated = self.serial + 1

        def after_post():
            # Reserve the issued serial so a replacement login cannot reuse it.
            self.serial = rotated
            self.assert_local_status('refresh in progress')
            while_held()

        result = self.during_request(self.saved, after_post, success=success, hold_refresh=True)
        self.assertEqual(result['serial'], rotated)
        return result

    def test_overlapping_saved_widgets_share_one_refresh_then_reopen(self):
        initial = self.directory(self.saved)
        self.assertEqual(len(initial['rows']), 237)

        def contender():
            blocked = self.directory(self.saved, success=False)
            self.assertEqual(blocked['connections'], 0)
            self.assertEqual(blocked['requests'], [])
            self.assertNotIn('Private fixture', str(blocked))

        first = self.during_refresh(contender, success=True)
        self.assertEqual(first['requests'], [['POST', '/oauth/token']] + initial['requests'])
        self.assertEqual(first['rows'], initial['rows'])
        reopened = self.directory(self.saved)
        self.assertEqual(reopened['requests'], initial['requests'])
        self.assertEqual(reopened['rows'], initial['rows'])

    def disconnect(self):
        disconnected = self.invoke(BASE + '?action=disconnect')
        self.assertIn('Connection: disconnected.', str(disconnected['details']))
        self.assertEqual(disconnected['connections'], 0)

    def assert_late_refresh_rejected(self, result):
        self.assertEqual(result['requests'], [['POST', '/oauth/token']])
        self.assertEqual(result['connections'], 1)
        self.assertNotIn('Private fixture', str(result))

    def test_late_widget_refresh_cannot_restore_disconnected_credentials(self):
        late = self.during_refresh(self.disconnect, success=False)
        self.assert_late_refresh_rejected(late)
        self.assert_local_status('disconnected')
        blocked = self.directory(self.saved, success=False)
        self.assertEqual(blocked['connections'], 0)
        self.assertEqual(blocked['requests'], [])

    def replace_account(self):
        self.disconnect()
        self.account = 'b'
        self.login()

    def assert_replacement_widget(self):
        self.assert_local_status('credentials stored')
        stale = self.directory(self.saved, success=False)
        self.assertTrue(all(method == 'GET' and not urlsplit(path).path.endswith('/items')
                            for method, path in stale['requests']))
        self.assertNotIn('Private fixture', str(stale))
        fresh = self.directory(self.sources)['rows'][0]['url']
        self.assertNotEqual(fresh, self.saved)
        rows = self.directory(fresh)['rows']
        self.assertEqual(len(rows), 237)
        self.assertTrue(all('Private fixture b ' in row['label'] for row in rows))

    def test_late_widget_refresh_cannot_overwrite_replacement_login(self):
        late = self.during_refresh(self.replace_account, success=False)
        self.assert_late_refresh_rejected(late)
        self.assert_replacement_widget()

    def assert_interrupted_get(self, target, path, change, initial):
        self.assertEqual(len(initial['requests']), 6)
        self.assertEqual(initial['requests'].count(['GET', path]), 1)
        self.assertEqual(initial['requests'][-1], ['GET', path])
        late = self.during_request(target, change, success=False, hold_get=path)
        self.assertEqual(late['requests'], initial['requests'])
        self.assertEqual(late['connections'], len(initial['requests']))
        self.assertNotIn('Private', str(late))

    def test_account_switch_during_final_list_get_discards_all_three_pages(self):
        initial = self.directory(self.saved)
        self.assertEqual(len(initial['rows']), 237)
        pages = [parse_qs(urlsplit(path).query)['page'][0] for _, path in initial['requests'] if '/items?' in path]
        self.assertEqual(pages, ['1', '2', '3'])
        self.assert_interrupted_get(self.saved, '/users/me/lists/1/items?extended=full&page=3&limit=100',
                                    self.replace_account, initial)
        self.assert_replacement_widget()

    def test_reselection_during_calendar_get_discards_the_old_membership(self):
        _, selected = self.calendar_links()
        initial = self.directory(selected)
        self.assertEqual([row['ident'] for row in initial['rows']], ['21', '31'])

        def select_liked_only():
            self.assertIn('select', self.invoke(BASE + '?action=choose', choice=[1])['events'])

        self.assert_interrupted_get(selected, CALENDAR, select_liked_only, initial)
        reopened = self.directory(selected)
        self.assertEqual(reopened['rows'], initial['rows'][1:])
        self.assertEqual(reopened['requests'], [request for request in initial['requests']
                                                if '/lists/1/items' not in request[1]])

    def test_exit_after_refresh_send_never_replays_the_saved_widget_grant(self):
        self.assertEqual(len(self.directory(self.saved)['rows']), 237)
        preferences, = (self.install.parent / 'profile').rglob('preferences.sqlite3')

        def choices():
            # Opening the store updates SQLite header bytes even when choices do not change.
            with closing(sqlite3.connect(preferences.as_uri() + '?mode=ro', uri=True)) as db:
                return db.execute('SELECT account, selected, revision, epoch, secret FROM selections '
                                  'CROSS JOIN preference_state CROSS JOIN widget_identity ORDER BY account').fetchall()

        before = choices()
        self.assertTrue(before)
        self.elapsed = 3600
        self.invoke(self.saved, interrupt_refresh=True)
        sent = self.elapsed
        self.assert_local_status('refresh in progress')

        # Reopening inside the 120-second claim cannot replay or extend it.
        for offset, expected in [(109, 'refresh in progress'), (120, 'login required'), (300, 'login required')]:
            with self.subTest(seconds_after_send=offset):
                self.elapsed = sent + offset - 10
                blocked = self.directory(self.saved, success=False)
                self.assertEqual(blocked['connections'], 0)
                self.assertEqual(blocked['requests'], [])
                self.assert_local_status(expected)
                self.assertTrue(choices() == before)

    def test_server_refresh_limit_requires_login_even_after_cooldown(self):
        self.elapsed = 3580
        rejected = self.directory(self.saved, success=False, limit_path='/oauth/token')
        self.assertEqual(rejected['connections'], 1)
        self.assertEqual(rejected['requests'], [['POST', '/oauth/token']])
        self.assert_local_status('login required', '140 seconds remaining')
        self.elapsed += 150
        stale = self.directory(self.saved, success=False)
        self.assertEqual(stale['connections'], 0)
        self.assertEqual(stale['requests'], [])
        self.assert_local_status('login required', 'none active')

    def test_last_page_and_detail_are_rejected_after_account_replacement(self):
        rows = self.directory(self.saved)['rows']
        first = rows[0]['actions']['Open paged list'][len('Container.Update('):-1]
        self.directory(first, success=False, fail=True)
        page = self.directory(first)['rows']
        self.assertEqual(page[:-1], rows[:20])
        last = page[-1]['actions']['Last page'][len('Container.Update('):-1]
        end = self.directory(last)['rows']
        self.assertEqual(end[0]['label'], 'Previous page')
        self.assertEqual(end[1:], rows[220:])
        detail = end[-1]['url']
        self.assertIn('Private fixture a 236', str(self.invoke(detail)['details']))
        self.invoke(BASE + '?action=disconnect')
        self.assertEqual(self.directory(self.saved, success=False)['requests'], [])
        self.account = 'b'
        self.login()
        for old in (self.saved, last):
            stale = self.directory(old, success=False)
            self.assertFalse(any('/items?' in path for _, path in stale['requests']))
        stale = self.invoke(detail)
        self.assertIn('unavailable', str(stale['details']))
        self.assertFalse(any('/items?' in path for _, path in stale['requests']))
        fresh = self.directory(self.sources)['rows'][0]['url']
        self.assertNotEqual(fresh, self.saved)
        self.assertIn('Private fixture b 236', self.directory(fresh)['rows'][-1]['label'])
