"""Search the selected catalogue, open containing lists and recheck saved links."""
from datetime import datetime, timezone
import runpy
from types import SimpleNamespace
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import (
    DevelopmentVideoTests, ROOT, PagedFramedService, VideoScreen, video, routes, service_runtime,
)


class CatalogueTests(DevelopmentVideoTests):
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
                                        'Filter results…', 'Change search'))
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
                self.assertEqual(len(dialogs[2][2]), 3)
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
            search_answers=[8, 4, 3, 5, 1, 0, 3, -1, 3, 6, 2, 9, 2, 8, -1], on_search_select=cross_premiere)
        self.assertTrue(success)
        dialogs = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(dialogs[1][2], ('All (8)', 'Movies (4)', 'Shows (4)', 'Only in one list (8)',
                                         'Released — newest first (3)', 'Upcoming — soonest first (3)',
                                         'Date unknown (2)', 'Upcoming movies (1)', 'Upcoming shows (2)',
                                         'Released movies (2)', 'Released shows (1)'))
        for index, order in ((2, 'BCA'), (4, 'EFD'), (10, 'GH'), (12, 'BA'), (14, 'EF')):
            self.assertEqual([label.split(' — ')[1] for label in dialogs[index][2][:-2]],
                             ['Match ' + letter for letter in order])
        self.assertTrue(dialogs[2][2][1].endswith('2026-01-01 UTC'))
        self.assertTrue(dialogs[4][2][1].endswith('2026-01-01 UTC'))
        self.assertIn(dialogs[4][2][1], screen.details[0][1])
        self.assertEqual(dialogs[6][-1], 1)
        self.assertEqual(dialogs[7][-1], 5)
        self.assertEqual(dialogs[8][-1], 3)
        self.assertTrue(all(label.endswith('Date unknown') for label in dialogs[10][2][:-2]))
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 5)
        # The open picker keeps the loaded snapshot. A fresh search sees both premieres as released.
        success, fresh = self.invoke('?action=search_catalogue', search_text='match', search_answers=[8, 4, -1])
        self.assertTrue(success)
        refreshed = [e for e in fresh.events if e[0] == 'search_select']
        self.assertEqual(refreshed[1][2][4:], ('Released — newest first (5)', 'Upcoming — soonest first (1)',
                                                'Date unknown (2)', 'Released movies (2)',
                                                'Released shows (3)'))
        self.assertEqual(refreshed[2][2][:2], dialogs[4][2][:2])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_date_sorted_search_keeps_original_show_for_folder_and_rejects_stale_choice(self, _clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-03'
        personal[1]['show']['first_aired'] = '2026-01-02T01:00:00Z'
        start = len(self.service.requests)
        # The only Upcoming show is the second original result and shares the movie's numeric ID.
        kwargs = dict(search_text='twin', search_answers=[2, 5, 2, 7, 0, 1])
        success, screen = self.invoke('?action=search_catalogue', **kwargs)
        self.assertTrue(success)
        dialogs = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(dialogs[1][2][5:], ('Upcoming — soonest first (2)', 'Upcoming movies (1)',
                                            'Upcoming shows (1)'))
        self.assertTrue(dialogs[2][2][0].startswith('Show — Twin'))
        self.assertEqual(dialogs[4][2], (dialogs[2][2][0], 'Filter results…', 'Change search'))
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
        self.connect_and_choose_lists()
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

    def test_change_search_rechecks_saved_selection_after_keyboard_before_display(self):
        self.catalogue_fixture()

        def configure(screen):
            def replace(_):
                self.invoke('?action=choose', setup_screen=lambda ui: setattr(ui, 'answer', [0]))
                return 'twin'
            screen.input = replace

        ok, screen = self.invoke('?action=search_catalogue', search_text='miss', search_answers=[0],
                                 on_search_select=configure)
        self.assertFalse(ok)
        self.assertEqual(sum(event[0] == 'search_select' for event in screen.events), 1)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Twin', repr(screen.events))
        self.assertFalse(screen.folders)

    def test_corrected_query_hands_off_to_the_filtered_show_not_same_id_movie(self):
        self.catalogue_fixture()
        start = len(self.service.requests)

        def configure(screen):
            screen.input = lambda _: 'WiN + mOO'

        ok, screen = self.invoke('?action=search_catalogue', search_text='another', search_answers=[2, 2, 3, 0, 1],
                                 on_search_select=configure)
        self.assertTrue(ok)
        self.assertEqual(len(self.service.requests) - start, 5)
        [url] = screen.folders
        self.assertNotIn('WiN', url)
        ok, folder = self.invoke('?' + urlsplit(url).query)
        self.assertTrue(ok)
        self.assertEqual(len(folder.rows), 2)
        self.assert_catalogue_reads(start)
