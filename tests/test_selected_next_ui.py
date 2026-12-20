"""Selected-list Next aired directories use fabricated account responses only."""
import unittest
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_auth import TokenSet
from resources.lib.trakt_client import ApiError, Response
from resources.lib import trakt_widget_routes as routes
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


class SelectedNextUITests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.watched = False
        self.intercept = self.series
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self,
                                    addon_id='plugin.video.homefx.development')

    def series(self, path):
        if path == '/shows/20/seasons?extended=full':
            return Response(200, body=[{'number': 1, 'ids': {'trakt': 201}, 'episode_count': 2}])
        if path == '/shows/20/seasons/1?extended=full':
            return Response(200, body=[{'ids': {'trakt': 20 + number}, 'title': 'Synthetic episode',
                'season': 1, 'number': number, 'first_aired': '2020-01-01T00:00:00Z'} for number in (1, 2)])
        if path.startswith('/shows/20/progress/watched?'):
            return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                {'number': number, 'completed': self.watched} for number in (1, 2)]}]})
        if path.startswith('/sync/playback?'):
            return Response(200, body=[])
        if path.startswith('/calendars/'):
            raise AssertionError('Next aired must not read the personal calendar')
        return None

    def url(self, route, **params):
        return routes.url(route, addon_id='plugin.video.homefx.development', **params)

    def render(self, target, widget=True):
        return super().render(target, widget=widget)

    def feed(self):
        self.assertEqual(self.render(self.url('trakt_next_sources')).state, 'ready')
        self.assertEqual(len(self.rows), 1)
        self.assertTrue(self.rows[0][2])
        target = self.rows[0][0]
        self.assertEqual(routes.parse(urlsplit(target).query)[0], 'trakt_next')
        return target

    def test_static_picker_and_source_do_not_read_episode_progress(self):
        class Forbidden:
            def __getattribute__(self, name):
                raise AssertionError('Static menu opened account runtime')
        self.assertEqual(self.ui.render(Forbidden(), 1, 'route=trakt_widget_menu', widget=True).state, 'ready')
        choices = {routes.parse(urlsplit(target).query)[0]: item.label for target, item, _ in self.rows}
        self.assertIn('selected lists', choices['trakt_next_sources'])
        self.assertIn('trakt_continue_sources', choices)
        self.assertIn('trakt_calendar_sources', choices)
        self.assertEqual(self.calls, [])
        self.feed()
        self.assertFalse(any(path.startswith(('/shows/', '/sync/', '/calendars/')) for path in self.calls))
        self.assertEqual(self.events, [])

    def test_terminal_episode_has_parent_identity_and_feed_only_context(self):
        target = self.feed()
        self.assertEqual(self.render(target).state, 'ready')
        self.assertEqual(len(self.rows), 1)
        detail, item, folder = self.rows[0]
        self.assertFalse(folder)
        self.assertEqual(item.label, 'Synthetic show — S1E1 — Synthetic episode')
        self.assertEqual(item.tag.values['type'], 'episode')
        self.assertEqual(item.tag.values['ids'], ({'trakt': '21', 'tvshow.trakt': '20'}, 'trakt'))
        self.assertEqual(item.tag.values['playcount'], 0)
        self.assertEqual((item.tag.values['season'], item.tag.values['episode']), (1, 1))
        scope = routes.parse(urlsplit(detail).query)[1]
        self.assertEqual(item.actions, [
            ('Browse seasons (reads Trakt history)', 'Container.Update(' +
             self.url('trakt_feed_seasons', feed='next', **scope) + ')'),
            ('Open Next aired', 'Container.Update(' + target + ')')])
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_next_details')
        self.assertEqual(set(params), {'ref', 'item'})
        self.assertTrue(all(len(value) == 64 for value in params.values()))
        self.assertIn('one earliest aired unwatched regular episode', self.categories[-1])
        self.assertEqual(self.ends, [(True, False)])
        self.assertEqual(self.events, [])
        self.assertEqual(self.render(detail, widget=False).state, 'ready')
        self.assertEqual(self.details[-1][0], item.label)
        self.assertIn('No playable source or playback action', self.details[-1][1])
        count = len(self.details)
        self.assertEqual(self.render(detail, widget=True).state, 'failed')
        self.assertEqual(len(self.details), count)

    def test_empty_offline_authorization_and_limit_remain_distinct(self):
        target = self.feed()
        self.watched = True
        self.assertEqual(self.render(target).state, 'empty')
        self.assertEqual(self.ends, [(True, False)])
        def failed(path):
            raise ApiError('transport')
        self.intercept = failed
        self.library = self.reopen()
        self.assertEqual(self.render(target).state, 'offline')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.intercept = self.series
        self.items = [{'type': 'show', 'show': {'ids': {'trakt': 20 + number},
                       'title': 'Synthetic show'}} for number in range(11)]
        self.library = self.reopen()
        self.assertEqual(self.render(target).state, 'selected_next_limit')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.assertIn('Use a per-show Next aired folder', self.categories[-1])
        self.store.disconnect()
        self.assertEqual(self.render(target).state, 'authorization_needed')
        self.assertEqual(self.details, [])

    def test_cancel_and_stale_selection_block_rows(self):
        target = self.feed()
        self.on_item = lambda: self.library.select_lists([])
        self.assertNotIn(self.render(target).state, {'ready', 'empty', 'partial'})
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.calls.clear()
        self.abort = True
        self.assertEqual(self.render(target).state, 'cancelled')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.events, [])

    def test_restart_and_selection_changes_keep_feed_but_account_change_rejects_it(self):
        target = self.feed()
        self.assertEqual(self.render(target).state, 'ready')
        detail = self.rows[0][0]
        self.library = self.reopen()
        self.assertEqual(self.feed(), target)
        self.assertEqual(self.render(target).state, 'ready')
        self.library.select_lists([])
        self.assertEqual(self.render(target).state, 'empty')
        self.assertEqual(self.render(detail, widget=False).state, 'unavailable')
        self.assertNotIn('Synthetic episode', self.details[-1][1])
        self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
        self.library = self.reopen()
        self.assertNotIn(self.render(target).state, {'ready', 'empty', 'partial'})
        self.assertEqual(self.rows, [])

    def test_saved_feed_advances_once_across_overlapping_lists_after_restart(self):
        def overlapping_lists(path):
            if path.startswith('/users/me/lists?'):
                return Response(200, body=[{'ids': {'trakt': number}, 'name': 'List ' + str(number)}
                                           for number in (1, 2)])
            return self.series(path)

        self.intercept = overlapping_lists
        self.library = self.reopen()
        self.library.select_lists(['trakt-list:1', 'trakt-list:2'])
        target = self.feed()
        self.assertEqual(self.render(target).state, 'ready')
        self.assertEqual(len(self.rows), 1)
        previous, first, _ = self.rows[0]
        self.assertEqual(first.tag.values['episode'], 1)

        def first_completed(path):
            if path.startswith('/shows/20/progress/watched?'):
                return Response(200, body={'seasons': [{'number': 1, 'episodes': [
                    {'number': 1, 'completed': True}, {'number': 2, 'completed': False}]}]})
            return overlapping_lists(path)

        self.intercept = first_completed
        self.library = self.reopen()
        self.calls.clear()
        self.assertEqual(self.render(target).state, 'ready')
        for number in (1, 2):
            self.assertTrue(any('/lists/' + str(number) + '/items?' in path for path in self.calls))
        self.assertEqual(self.calls.count('/shows/20/seasons?extended=full'), 1)
        self.assertEqual(len(self.rows), 1)
        current, second, _ = self.rows[0]
        self.assertEqual(second.tag.values['episode'], 2)
        self.assertNotEqual(previous, current)
        self.assertEqual(self.render(previous, widget=False).state, 'unavailable')
        self.assertNotIn('Synthetic episode', self.details[-1][1])
        self.assertEqual(self.render(current, widget=False).state, 'ready')
        self.assertEqual(self.details[-1][0], 'Synthetic show — S1E2 — Synthetic episode')

    def test_detail_rechecks_watched_membership(self):
        target = self.feed()
        self.assertEqual(self.render(target).state, 'ready')
        detail = self.rows[0][0]
        self.watched = True
        self.library = self.reopen()
        self.assertEqual(self.render(detail, widget=False).state, 'unavailable')
        self.assertNotIn('Synthetic episode', self.details[-1][1])

    def test_route_schema_rejects_raw_ids_extra_scope_and_duplicates_before_reads(self):
        ref, item = 'a' * 64, 'b' * 64
        for query in ['route=trakt_next', 'route=trakt_next&ref=20',
                      'route=trakt_next&ref=' + ref + '&item=' + item,
                      'route=trakt_next&ref=' + ref + '&ref=' + ref,
                      'route=trakt_next_sources&ref=' + ref,
                      'route=trakt_next_details&ref=' + ref + '&item=' + item + '&season=1']:
            self.assertEqual(self.render('?' + query).state, 'failed')
        self.assertEqual(self.calls, [])
        for route, params in [('trakt_next_sources', {}), ('trakt_next', {'ref': ref}),
                              ('trakt_next_details', {'ref': ref, 'item': item})]:
            self.assertEqual(routes.parse(urlsplit(self.url(route, **params)).query), (route, params))
