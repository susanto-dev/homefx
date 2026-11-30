"""Discovered-show navigation stays within current opaque result scope."""
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_auth import AuthError, TokenSet
from resources.lib.trakt_client import ApiError, Response


class DiscoverySeriesTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.results = [{'ids': {'trakt': 77, 'tmdb': 770}, 'title': 'Discovered synthetic show'}]
        self.seasons = [self.season(number, count) for number, count in [(0, 1), (1, 5), (2, 1)]]
        self.episodes = {0: [self.episode(0, 1)], 1: [self.episode(1, number) for number in range(1, 6)],
                         2: [self.episode(2, 1)]}
        self.episodes[1][3]['first_aired'] = '2099-01-01T00:00:00Z'
        self.episodes[1][4]['first_aired'] = None
        self.progress = {'seasons': [{'number': 1, 'episodes': [
            {'number': 1, 'completed': False}, {'number': 2, 'completed': False},
            {'number': 3, 'completed': True}, {'number': 4, 'completed': False}]},
            {'number': 2, 'episodes': [{'number': 1, 'completed': False}]}]}
        self.pauses = [{'type': 'episode', 'progress': 40, 'paused_at': '2020-01-02T00:00:00Z',
                        'show': {'ids': {'trakt': 77}}, 'episode': {'ids': {'trakt': 77102}}}]
        self.intercept = self.response
        self.library = self.reopen()
        self.ref, self.item_ref, self.result_ref = self.references()
        self.calls.clear()

    @staticmethod
    def season(number, count):
        return {'number': number, 'ids': {'trakt': 7700 + number}, 'episode_count': count}

    @staticmethod
    def episode(season, number):
        return {'ids': {'trakt': 77000 + season * 100 + number}, 'season': season, 'number': number,
                'title': 'Synthetic episode', 'first_aired': '2020-01-01T00:00:00Z'}

    def response(self, path):
        if path.startswith('/search/'):
            kind = urlsplit(path).path.rsplit('/', 1)[1]
            return Response(200, body=[{'type': kind, kind: result} for result in self.results])
        if '/related?' in path:
            return Response(200, body=self.results)
        if path == '/shows/77/seasons?extended=full':
            return Response(200, body=self.seasons)
        if path.startswith('/shows/77/seasons/'):
            number = int(urlsplit(path).path.rsplit('/', 1)[1])
            return Response(200, body=self.episodes.get(number, []))
        if path.startswith('/shows/77/progress/watched?'):
            return Response(200, body=self.progress)
        if path.startswith('/sync/playback?'):
            return Response(200, body=self.pauses)
        return None

    def references(self, kind='show'):
        ref = self.library.widget_sources()['items'][0]['ref']
        row = next(row for row in self.library.widget_list(ref)['items'] if row['kind'] == kind)
        result = self.library.widget_discovery(ref, row['item_ref'], 'search')['items'][0]
        return ref, row['item_ref'], result['result_ref']

    def arguments(self):
        return self.ref, self.item_ref, 'search', self.result_ref

    def test_seasons_use_discovered_show_identity_without_selecting_it(self):
        result = self.library.widget_discovery_seasons(*self.arguments())
        self.assertEqual([row['season'] for row in result['items']], [1, 2])
        self.assertEqual(result['items'][0]['total'], 5)
        self.assertEqual(result['items'][0]['watched'], 1)
        self.assertEqual(result['items'][0]['unknown_watched'], 1)
        self.assertTrue(all(row['show_trakt_id'] == 77
                            and row['show_title'] == 'Discovered synthetic show' for row in result['items']))
        self.assertFalse(any(path.startswith('/shows/20/') or '/seasons/0?' in path for path in self.calls))
        self.assertEqual(self.preferences.snapshot('synthetic-a')[1], ['trakt-list:1'])
        self.assertFalse(any(row.get('show', {}).get('ids', {}).get('trakt') == 77 for row in self.items))

    def test_episode_join_filter_order_and_details_keep_result_scope(self):
        rows = self.library.widget_discovery_episodes(*self.arguments(), 1)['items']
        self.assertEqual([row['episode'] for row in rows], [1, 2, 3, 4, 5])
        self.assertEqual([row['watched'] for row in rows], [False, False, True, False, None])
        self.assertTrue(all(row['show_trakt_id'] == 77 and not row['playable'] for row in rows))
        filtered = self.library.widget_discovery_episodes(*self.arguments(), 1, episode_filter='aired_unwatched')['items']
        self.assertEqual([row['episode'] for row in filtered], [2, 1])
        detail = self.library.widget_discovery_episode_details(*self.arguments(), 1, 2)
        self.assertEqual(detail['items'], [rows[1]])
        self.assertFalse(any('/seasons/2?' in path for path in self.calls))
        self.assertEqual(self.calls.count('/shows/77/seasons?extended=full'), 1)

    def test_invalid_regular_season_episode_and_filter_fail_before_reads(self):
        for season in (0, -1, True, 1.0, '1', None, 10001):
            with self.subTest(season=season), self.assertRaises(ApiError):
                self.library.widget_discovery_episodes(*self.arguments(), season)
            with self.assertRaises(ApiError):
                self.library.widget_discovery_episode_details(*self.arguments(), season, 1)
        for episode in (0, True, '1', 10001):
            with self.assertRaises(ApiError):
                self.library.widget_discovery_episode_details(*self.arguments(), 1, episode)
        for selection in (None, True, 'all\n', 'unfinished'):
            with self.assertRaises(ApiError):
                self.library.widget_discovery_episodes(*self.arguments(), 1, episode_filter=selection)
        self.assertEqual(self.calls, [])

    def test_movie_results_and_wrong_result_domain_never_read_series(self):
        ref, item, result = self.references('movie')
        self.calls.clear()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_seasons(ref, item, 'search', result)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_episodes(ref, item, 'search', result, 1)
        with self.assertRaises(ApiError):
            self.library.widget_discovery_seasons(self.ref, self.item_ref, 'related', self.result_ref)
        with self.assertRaises(ApiError):
            self.library.widget_discovery_seasons(self.ref, self.item_ref, 'search', result)
        self.assertFalse(any(path.startswith('/shows/') for path in self.calls))

    def test_missing_season_and_changed_count_fail_before_history(self):
        self.seasons = [self.seasons[1]]
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_episodes(*self.arguments(), 2)
        self.assertFalse(any('/progress/' in path or '/sync/' in path or '/seasons/2?' in path for path in self.calls))
        self.calls.clear()
        self.seasons[0]['episode_count'] = 4
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, 'incomplete_series'):
            self.library.widget_discovery_episodes(*self.arguments(), 1)
        self.assertFalse(any('/progress/' in path or '/sync/' in path for path in self.calls))

    def test_unknown_count_is_valid_but_wrong_season_and_malformed_history_fail(self):
        self.seasons[1]['episode_count'] = None
        self.assertEqual(len(self.library.widget_discovery_episodes(*self.arguments(), 1)['items']), 5)
        self.episodes[1][0]['season'] = 2
        self.library = self.reopen()
        self.calls.clear()
        with self.assertRaises(ApiError):
            self.library.widget_discovery_episodes(*self.arguments(), 1)
        self.assertFalse(any('/progress/' in path or '/sync/' in path for path in self.calls))
        self.episodes[1][0]['season'] = 1
        self.progress['seasons'][0]['episodes'][0]['completed'] = 'false'
        self.library = self.reopen()
        with self.assertRaises(ApiError):
            self.library.widget_discovery_episodes(*self.arguments(), 1, episode_filter='aired_unwatched')

    def test_fresh_invocation_rechecks_source_result_season_and_episode_membership(self):
        first = self.library.widget_discovery_episode_details(*self.arguments(), 1, 2)['items']
        self.library = self.reopen()
        self.assertEqual(self.library.widget_discovery_episode_details(*self.arguments(), 1, 2)['items'], first)
        self.episodes[1].pop(1)
        self.seasons[1]['episode_count'] = 4
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_episode_details(*self.arguments(), 1, 2)
        self.results = []
        self.library = self.reopen()
        self.calls.clear()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_seasons(*self.arguments())
        self.assertFalse(any(path.startswith('/shows/') for path in self.calls))
        self.results = [{'ids': {'trakt': 77}, 'title': 'Discovered synthetic show'}]
        self.items = self.items[:1]
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_seasons(*self.arguments())

    def test_nested_account_selection_clear_and_revision_changes_stop_history_reads(self):
        for mutation in ('account', 'selection', 'clear', 'revision'):
            with self.subTest(mutation=mutation):
                self.setUp()
                revision = [0]
                original = self.response
                def changed(path):
                    if path.startswith('/shows/77/seasons/1?'):
                        if mutation == 'account':
                            self.store.install(TokenSet('synthetic-b', 'synthetic-refresh', 10000))
                        elif mutation == 'selection':
                            self.preferences.save('synthetic-a', [])
                        elif mutation == 'clear':
                            self.preferences.clear_all()
                        else:
                            revision[0] += 1
                    return original(path)
                self.intercept = changed
                with patch.object(self.library, '_data_revision', side_effect=lambda: revision[0]):
                    with self.assertRaises((AuthError, ApiError)):
                        self.library.widget_discovery_episodes(*self.arguments(), 1)
                self.assertFalse(any('/progress/' in path or '/sync/' in path for path in self.calls))
                self.assertIsNone(self.library._generation)

    def test_season_join_guard_stops_later_seasons_and_late_render_guard(self):
        original = self.response
        def changed(path):
            if path.startswith('/shows/77/seasons/1?'):
                self.preferences.save('synthetic-a', [])
            return original(path)
        self.intercept = changed
        with self.assertRaises((AuthError, ApiError)):
            self.library.widget_discovery_seasons(*self.arguments())
        self.assertFalse(any('/seasons/2?' in path or '/progress/' in path for path in self.calls))
        self.intercept = self.response
        self.preferences.save('synthetic-a', ['trakt-list:1'])
        self.library = self.reopen()
        result = self.library.widget_discovery_episodes(*self.arguments(), 1)
        self.preferences.clear_all()
        with self.assertRaises((AuthError, ApiError)):
            result['guard']()

    def test_complete_index_validation_and_series_limits_precede_history(self):
        self.seasons.append(dict(self.seasons[1]))
        with self.assertRaises(ApiError):
            self.library.widget_discovery_episodes(*self.arguments(), 1)
        self.assertFalse(any('/progress/' in path or '/sync/' in path for path in self.calls))
        self.seasons = [self.season(number, 0) for number in range(1, 52)]
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, 'series_limit_exceeded'):
            self.library.widget_discovery_episodes(*self.arguments(), 1)

    def test_existing_public_episode_view_keeps_specials_and_read_contract(self):
        rows = self.library.episode_view(77, 0)
        self.assertEqual([(row['season'], row['episode']) for row in rows], [(0, 1)])
        self.assertFalse(any(path == '/shows/77/seasons?extended=full' for path in self.calls))
        self.assertTrue(any('/progress/' in path for path in self.calls))
        self.assertTrue(any('/sync/' in path for path in self.calls))


if __name__ == '__main__':
    unittest.main()
