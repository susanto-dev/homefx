"""Synthetic selected-list catalogue navigation without Kodi or service access."""
from datetime import datetime, timezone
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import routes as preview
from resources.lib import trakt_widget_routes as routes
from resources.lib.trakt_client import Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


class CatalogueTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addon = 'plugin.video.homefx.development'
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self, addon_id=self.addon)
        self.movie = {'type': 'movie', 'movie': {'title': 'Movie', 'ids': {'trakt': 10}}}
        self.show = {'type': 'show', 'show': {'title': 'Show', 'ids': {'trakt': 10}}}
        self.lists = {1: [self.movie], 2: [self.movie, self.show]}
        self.intercept = self.reply
        self.library = self.reopen()
        self.library.select_lists(['trakt-list:1', 'trakt-list:2'])
        self.calls.clear()

    def reply(self, path):
        if path.startswith('/users/me/lists?'):
            return Response(200, body=[{'ids': {'trakt': n}, 'name': 'Private ' + str(n)} for n in self.lists])
        for n in self.lists:
            if '/lists/' + str(n) + '/items?' in path:
                return Response(200, body=self.lists[n])
        return None

    def url(self, route, **params):
        return routes.url(route, addon_id=self.addon, **params)

    def choices(self):
        self.assertEqual(self.render(self.url('trakt_widget_menu'), widget=True).state, 'ready')
        source, menu, folder = self.rows[9]
        self.assertTrue(folder)
        self.assertEqual(menu.label, 'Titles across selected lists')
        self.assertEqual(source, self.url('trakt_catalogue_sources'))
        self.assertEqual(self.render(source, widget=True).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows],
                         ['All', 'Movies', 'Shows', 'Shared (in 2 or more lists)',
                          'Released — newest first', 'Upcoming — soonest first', 'Next 30 days', 'Date unknown',
                          'Only in one list', 'Released movies — newest first', 'Premiered shows — newest first',
                          'Upcoming movies — soonest first', 'Upcoming show premieres — soonest first'])
        targets = {}
        for url, item, folder in self.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(url).query)
            self.assertEqual(route, 'trakt_catalogue')
            page = self.url('trakt_catalogue_page', **params, page=1)
            self.assertEqual(item.actions, [('Open paged list', 'Container.Update(' + page + ')')])
            targets[params['feed']] = url
        return targets

    def test_mixed_identity_shared_counts_no_history_or_modal_widget_reads(self):
        choices = self.choices()
        self.assertTrue(all(path == '/users/settings' for path in self.calls))
        for feed, types in [('catalogue_all', ['movie', 'tvshow']), ('catalogue_movies', ['movie']),
                            ('catalogue_shows', ['tvshow']), ('catalogue_shared', ['movie'])]:
            self.assertEqual(self.render(choices[feed], widget=True).state, 'ready')
            self.assertEqual([item.tag.values['type'] for _, item, _ in self.rows], types)
            for detail, item, folder in self.rows:
                self.assertFalse(folder)
                self.assertNotIn('playcount', item.tag.values)
                self.assertIn('Selected lists: ' + ('2' if item.label == 'Movie' else '1'), item.tag.values['plot'])
                route, scope = routes.parse(urlsplit(detail).query)
                self.assertEqual(route, 'trakt_catalogue_details')
                self.assertEqual(scope['feed'], feed)
                self.assertNotIn('Private', detail + repr(item.actions))
        self.assertEqual(self.render(detail, widget=True).state, 'failed')
        self.assertEqual(self.events, [])
        self.assertEqual(self.details, [])
        self.assertEqual(self.render(detail).state, 'ready')
        self.assertIn('Selected lists: 2', self.details[-1][1])
        self.assertIn('Watch status: unknown', self.details[-1][1])
        self.assertFalse(any('/watched' in path or '/sync/' in path or '/shows/' in path for path in self.calls))
        self.lists[2] = [self.show]
        self.library = self.reopen()
        self.assertEqual(self.render(detail).state, 'unavailable')
        self.assertEqual(self.render(choices['catalogue_shared'], widget=True).state, 'empty')

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_date_widgets_show_utc_event_and_recheck_detail_links(self, clock):
        choices = self.choices()
        self.movie['movie']['released'] = '2025-12-31'
        self.show['show']['first_aired'] = '2026-01-03T01:00:00+02:00'
        for feed, label in [('released', 'Movie release 2025-12-31 UTC — Movie'),
                            ('upcoming', 'Show premiere 2026-01-02 UTC — Show'),
                            ('next_30', 'Show premiere 2026-01-02 UTC — Show'),
                            ('released_movies', 'Movie release 2025-12-31 UTC — Movie'),
                            ('upcoming_shows', 'Show premiere 2026-01-02 UTC — Show')]:
            target = choices['catalogue_' + feed]
            self.assertEqual(self.render(target, widget=True).state, 'ready')
            [(detail, item, folder)] = self.rows
            self.assertFalse(folder)
            self.assertEqual(item.label, label)
            self.assertNotIn('playcount', item.tag.values)
            self.assertEqual(self.render(detail).state, 'ready')
            self.assertEqual(self.details[-1][0], label)
            self.assertIn('Watch status: unknown', self.details[-1][1])
        clock.return_value = datetime(2026, 2, 1, tzinfo=timezone.utc)
        self.assertEqual(self.render(detail).state, 'unavailable')
        del self.show['show']['first_aired']
        self.library = self.reopen()
        self.assertEqual(self.render(choices['catalogue_undated'], widget=True).state, 'ready')
        self.assertEqual(self.rows[0][1].label, 'Show premiere date unknown — Show')
        self.assertEqual(self.render(choices['catalogue_all'], widget=True).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows], ['Movie', 'Show'])
        self.assertFalse(any('/watched' in path or '/sync/' in path or '/shows/' in path for path in self.calls))

    def test_discovery_and_seasons_use_real_source_list_not_catalogue_reference(self):
        target = self.choices()['catalogue_all']
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        refs = [item['ref'] for item in self.library.widget_sources()['items']]
        for number, (_, item, _) in enumerate(self.rows):
            source = self.library.widget_list(refs[number])['items'][number]
            fields = dict(ref=refs[number], item=source['item_ref'])
            actions = dict(item.actions)
            search = self.url('trakt_discovery_page', **fields, mode='search', page=1)
            self.assertEqual(actions['Search this title (Trakt)'], 'Container.Update(' + search + ')')
            if number == 0:
                related = self.url('trakt_discovery_page', **fields, mode='related', page=1)
                self.assertEqual(actions['Find related movies (Trakt)'], 'Container.Update(' + related + ')')
            else:
                self.assertEqual(actions['Browse seasons (reads Trakt history)'],
                                 'Container.Update(' + self.url('trakt_seasons', **fields) + ')')
            self.assertEqual(len(actions), 4)
            self.assertIn('Show containing lists', actions)
            self.assertIn('Open paged list', actions)

    def test_pages_keep_feed_details_and_guard_against_stale_selection(self):
        target = self.choices()['catalogue_movies']
        self.lists[1] = [{'type': 'movie', 'movie': {'title': 'Title ' + str(n), 'ids': {'trakt': n}}}
                         for n in range(100, 145)]
        _, params = routes.parse(urlsplit(target).query)
        def page(n):
            return self.url('trakt_catalogue_page', **params, page=n)
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        detail, item, _ = self.rows[-1]
        self.assertEqual(dict(item.actions)['Open paged list'], 'Container.Update(' + page(1) + ')')
        self.library = self.reopen()
        self.assertEqual(self.render(page(1), widget=True).state, 'ready')
        self.assertEqual(self.rows[-1][0], page(2))
        self.assertEqual(self.rows[-1][1].actions, [('Last page', 'Container.Update(' + page(3) + ')')])
        self.assertEqual(self.render(page(3), widget=True).state, 'ready')
        self.assertEqual(self.rows[-1][0], detail)
        self.assertIn('Page 3 of 3', self.categories[-1])
        self.on_item = lambda: self.library.select_lists([])
        self.assertEqual(self.render(page(1), widget=True).state, 'changed')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_containing_lists_action_carries_the_same_scope_across_every_view_and_page(self, clock):
        self.movie['movie']['released'] = '2025-01-01'
        self.show['show']['first_aired'] = '2026-01-15T12:00:00Z'
        self.lists[1].append({'type': 'movie', 'movie': {'ids': {'trakt': 50}, 'title': 'Undated'}})
        self.lists[1].extend([
            {'type': 'movie', 'movie': {'ids': {'trakt': 60}, 'title': 'Future', 'released': '2026-03-01'}},
            {'type': 'show', 'show': {'ids': {'trakt': 60}, 'title': 'Past', 'first_aired': '2025-01-01T12:00:00Z'}}])
        for feed, target in self.choices().items():
            _, scope = routes.parse(urlsplit(target).query)
            for url in (target, self.url('trakt_catalogue_page', **scope, page=1)):
                with self.subTest(feed=feed, paged=url != target):
                    self.assertEqual(self.render(url, widget=True).state, 'ready')
                    for detail, tile, _ in self.rows:
                        _, params = routes.parse(urlsplit(detail).query)
                        link = self.url('trakt_catalogue_lists', **params)
                        self.assertEqual(dict(tile.actions)['Show containing lists'], 'Container.Update(' + link + ')')
                        self.assertEqual(self.render(link, widget=True).state, 'ready')
                        self.assertTrue(self.rows)
                        self.assertTrue(all(folder for _, _, folder in self.rows))
                        for _, item, _ in self.rows:
                            self.assertEqual(dict(item.actions)['Return to catalogue'], 'Container.Update(' + target + ')')
        self.assertFalse(any('/watched' in path or '/sync/' in path or '/shows/' in path for path in self.calls))

    def test_duplicate_names_are_distinguished_and_membership_guard_blocks_staged_rows(self):
        def duplicate_names(path):
            if path.startswith('/users/me/lists?'):
                return Response(200, body=[{'ids': {'trakt': n}, 'name': '[B]Same[/B]'} for n in self.lists])
            return self.reply(path)
        self.intercept = duplicate_names
        self.library = self.reopen()
        choices = self.choices()
        self.assertEqual(self.render(choices['catalogue_shared'], widget=True).state, 'ready')
        [(detail, tile, _)] = self.rows
        command = dict(tile.actions)['Show containing lists']
        self.assertNotIn('Same', repr(tile.actions) + repr(tile.tag.values))
        target = command[len('Container.Update('):-1]
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual([item.label for _, item, _ in self.rows],
                         ['1. Personal — (B)Same(/B)', '2. Personal — (B)Same(/B)'])
        self.assertNotEqual(self.rows[0][0], self.rows[1][0])
        self.assertTrue(all('Same' not in url + repr(item.actions) for url, item, _ in self.rows))
        self.on_item = lambda: self.library.select_lists([])
        self.assertEqual(self.render(target, widget=True).state, 'changed')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])

    def test_over_limit_fails_before_list_item_reads(self):
        target = self.choices()['catalogue_all']
        self.lists.update({n: [] for n in range(3, 7)})
        self.library = self.reopen()
        self.library.select_lists(['trakt-list:' + str(n) for n in self.lists])
        self.calls.clear()
        self.assertEqual(self.render(target, widget=True).state, 'catalogue_limit')
        self.assertIn('5 selected lists and 10,000 unique titles', self.categories[-1])
        self.assertFalse(any('/items?' in path for path in self.calls))
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])

    def test_catalogue_feed_does_not_cross_into_episode_dashboard_or_public_routes(self):
        ref, item = 'a' * 64, 'b' * 64
        scope = dict(feed='catalogue_all', ref=ref)
        for name, fields in [('trakt_catalogue_sources', {}), ('trakt_catalogue', scope),
                             ('trakt_catalogue_details', dict(scope, item=item)),
                             ('trakt_catalogue_lists', dict(scope, item=item)),
                             ('trakt_catalogue_page', dict(scope, page=1))]:
            valid = self.url(name, **fields)
            with self.assertRaises(ValueError):
                preview.parse(urlsplit(valid).query)
            invalid = [valid + '&filter=all', valid + '&feed=next']
            if fields:
                invalid.extend(valid.replace('catalogue_all', feed) for feed in ('dashboard_all', 'next', 'all'))
            for url in invalid:
                self.assertEqual(self.render(url, widget=True).state, 'failed')
        for name in ('trakt_selected_episodes', 'trakt_dashboard_shows', 'trakt_feed_seasons'):
            with self.assertRaises(ValueError):
                self.url(name, **scope, **({'item': item} if name == 'trakt_feed_seasons' else {}))
        self.assertEqual(self.calls, [])
