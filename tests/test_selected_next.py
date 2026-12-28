"""Bounded selected-show aggregation with synthetic account and series data."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib import trakt_views
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError, ListRef
from resources.lib.trakt_library import Library, MemoryCache
from resources.lib.trakt_preferences import AccountPreferences, PreferencesError

NOW = datetime(2026, 11, 14, tzinfo=timezone.utc)


class NextSession:
    def __init__(self):
        self.generation, self.data_revision, self.account = 1, 0, 'synthetic-a'
        self.calls, self.responses, self.hook = [], {('paused',): []}, lambda key: None

    def cache_key(self):
        return self.generation

    def assert_current(self, generation):
        if generation != self.generation:
            raise AuthError('session_changed')

    def read(self, operation, *args):
        key = (operation,) + args
        self.calls.append(key)
        self.hook(key)
        if operation == 'settings':
            return {'user': {'ids': {'uuid': self.account}}}
        return deepcopy(self.responses[key])


class SelectedNextTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.profile = temporary.name
        self.preferences = AccountPreferences(self.profile)
        self.session = NextSession()
        self.session.responses[('lists',)] = [ListRef(i, 'me', 'Synthetic ' + str(i), True) for i in range(1, 7)]
        self.choose([1, 2])
        self.series(10)
        self.series(20)
        self.list_shows(1, [10, 20])
        self.list_shows(2, [20])
        self.library = self.reopen()
        clock = patch.object(trakt_views, '_now', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)

    def choose(self, ids):
        self.preferences.save('synthetic-a', ['trakt-list:' + str(ident) for ident in ids])

    def reopen(self):
        return Library(self.session, preferences=AccountPreferences(self.profile), cache=MemoryCache(ttl=0))

    def source(self):
        return self.library.widget_next_sources()['items'][0]['ref']

    def list_shows(self, ident, shows):
        self.session.responses[('list_items', 'me', ident)] = [
            {'type': 'show', 'show': {'ids': {'trakt': show}, 'title': 'Synthetic show ' + str(show)}}
            for show in shows]

    def series(self, ident, seasons=1, episodes=2, declared=True):
        self.session.responses[('show_seasons', ident)] = {'show_id': ident, 'seasons': [
            {'number': number, 'ids': {'trakt': ident * 100 + number},
             'episode_count': episodes if declared else None} for number in range(1, seasons + 1)]}
        self.session.responses[('show_progress', ident, False)] = {'show_id': ident, 'progress': {'seasons': [
            {'number': number, 'episodes': [{'number': ep, 'completed': False} for ep in range(1, episodes + 1)]}
            for number in range(1, seasons + 1)]}}
        for number in range(1, seasons + 1):
            self.session.responses[('season_episodes', ident, number)] = {'show_id': ident, 'episodes': [
                {'ids': {'trakt': ident * 100000 + number * 10000 + ep}, 'title': 'Synthetic episode',
                 'season': number, 'number': ep, 'first_aired': '2020-01-01T00:00:00Z'}
                for ep in range(1, episodes + 1)]}

    def test_source_and_empty_selection_only_read_identity(self):
        ref = self.source()
        self.assertEqual(self.session.calls, [('settings',)])
        self.choose([])
        result = self.library.widget_next(ref)
        self.assertEqual(result['items'], [])
        self.assertEqual(self.session.calls, [('settings',)])
        self.choose([1])
        with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
            result['guard']()

    def test_dedup_complete_join_reuses_pauses_without_cache_and_preserves_refs(self):
        ref = self.source()
        result = self.library.widget_next(ref)
        rows = result['items']
        self.assertEqual([(row['show_trakt_id'], row['episode']) for row in rows], [(10, 1), (20, 1)])
        self.assertTrue(all(row['watched'] is False and row['playable'] is False for row in rows))
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertEqual(self.session.calls.count(('show_seasons', 20)), 1)
        self.library = self.reopen()
        self.assertEqual(self.source(), ref)
        self.assertEqual(self.library.widget_next(ref)['items'], rows)
        self.assertEqual(self.library.widget_next_details(ref, rows[0]['item_ref'])['items'], [rows[0]])
        self.choose([2])
        self.library = self.reopen()
        self.assertEqual(self.source(), ref)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_next_details(ref, rows[0]['item_ref'])

    def test_narrative_next_known_evidence_and_unfinished_then_air_order(self):
        self.list_shows(1, [30, 20, 10])
        self.list_shows(2, [])
        self.series(30)
        self.session.responses[('show_progress', 10, False)]['progress']['seasons'][0]['episodes'][0]['completed'] = True
        self.session.responses[('season_episodes', 20, 1)]['episodes'][0]['first_aired'] = '2025-01-01T00:00:00Z'
        self.session.responses[('paused',)] = [{'type': 'episode', 'progress': 40,
            'paused_at': '2026-01-01T00:00:00Z', 'show': {'ids': {'trakt': 30}},
            'episode': {'ids': {'trakt': 3010001}}}]
        rows = self.library.widget_next(self.source())['items']
        self.assertEqual([(row['show_id'], row['episode']) for row in rows], [(30, 1), (20, 1), (10, 2)])
        self.session.responses[('show_progress', 20, False)]['progress']['seasons'] = []
        self.session.responses[('season_episodes', 30, 1)]['episodes'][0]['first_aired'] = None
        self.session.responses[('season_episodes', 30, 1)]['episodes'][1]['first_aired'] = '2030-01-01T00:00:00Z'
        self.assertEqual([row['show_id'] for row in self.library.widget_next(self.source())['items']], [10])

    def test_unsupported_counts_and_conflicting_duplicate_shows(self):
        self.session.responses[('list_items', 'me', 2)].append({'type': 'person', 'person': {'ids': {'trakt': 5}}})
        self.assertEqual(self.library.widget_next(self.source())['unsupported_count'], 1)
        self.session.responses[('list_items', 'me', 2)][0]['show']['title'] = 'Conflicting title'
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
            self.library.widget_next(self.source())
        self.assertNotIn(('paused',), self.session.calls)

    def test_list_and_show_bounds_fail_before_series_reads(self):
        self.choose([1, 2, 3, 4, 5, 6])
        with self.assertRaisesRegex(ApiError, 'selected_next_limit'):
            self.library.widget_next(self.source())
        self.assertEqual(self.session.calls, [('settings',)])
        self.choose([1])
        self.list_shows(1, list(range(1, 12)))
        with self.assertRaisesRegex(ApiError, 'selected_next_limit'):
            self.library.widget_next(self.source())
        self.assertFalse(any(call[0] in {'paused', 'show_seasons'} for call in self.session.calls))

    def test_exact_list_show_and_season_bounds_succeed(self):
        self.choose([1, 2, 3, 4, 5])
        for ident in range(1, 6):
            self.list_shows(ident, [ident * 2, ident * 2 + 1])
        for ident in range(2, 12):
            self.series(ident, seasons=5, episodes=1)
        self.assertEqual(len(self.library.widget_next(self.source())['items']), 10)
        self.assertEqual(sum(call[0] == 'season_episodes' for call in self.session.calls), 50)
        self.assertEqual(self.session.calls.count(('paused',)), 1)

    def test_aggregate_season_overflow_rejects_after_prior_show_without_partial_rows(self):
        self.series(10, seasons=25, episodes=1)
        self.series(20, seasons=26, episodes=1)
        with self.assertRaisesRegex(ApiError, 'selected_next_limit'):
            self.library.widget_next(self.source())
        self.assertIn(('show_progress', 10, False), self.session.calls)
        self.assertNotIn(('season_episodes', 20, 1), self.session.calls)
        self.assertIsNone(self.library._generation)

    def test_episode_bound_exact_then_overflow_for_declared_and_unknown_counts(self):
        self.series(10, episodes=2500)
        self.series(20, episodes=2500)
        self.assertEqual(len(self.library.widget_next(self.source())['items']), 2)
        for declared in (True, False):
            with self.subTest(declared=declared):
                self.series(20, episodes=2501, declared=declared)
                with self.assertRaisesRegex(ApiError, 'selected_next_limit'):
                    self.library.widget_next(self.source())

    def test_failure_after_first_show_discards_whole_result(self):
        def fail(key):
            if key == ('show_seasons', 20):
                raise ApiError('service')
        self.session.hook = fail
        with self.assertRaisesRegex(ApiError, 'service'):
            self.library.widget_next(self.source())
        self.assertIn(('show_progress', 10, False), self.session.calls)
        self.assertIsNone(self.library._generation)

    def test_account_revision_selection_and_clear_changes_stop_following_reads(self):
        for change in ('account', 'revision', 'selection', 'clear'):
            with self.subTest(change=change):
                self.setUp()
                self.series(10, seasons=2)
                def mutate(key, change=change):
                    if key == ('season_episodes', 10, 1):
                        if change == 'account':
                            self.session.generation += 1
                            self.session.account = 'synthetic-b'
                        elif change == 'revision':
                            self.session.data_revision += 1
                        elif change == 'selection':
                            self.choose([2])
                        else:
                            self.preferences.clear_all()
                self.session.hook = mutate
                with self.assertRaises((AuthError, ApiError)):
                    self.library.widget_next(self.source())
                self.assertNotIn(('season_episodes', 10, 2), self.session.calls)
                self.assertNotIn(('show_progress', 10, False), self.session.calls)
                self.assertIsNone(self.library._generation)

    def test_final_guard_and_removed_result_membership(self):
        ref = self.source()
        result = self.library.widget_next(ref)
        item = result['items'][0]['item_ref']
        self.choose([2])
        with self.assertRaises((AuthError, ApiError)):
            result['guard']()
        self.choose([1, 2])
        self.session.responses[('show_progress', 10, False)]['progress']['seasons'][0]['episodes'][0]['completed'] = True
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_next_details(ref, item)

    def test_invalid_refs_do_not_read_and_feed_domains_are_isolated(self):
        with self.assertRaises(ApiError):
            self.library.widget_next('not a ref')
        with self.assertRaises(ApiError):
            self.library.widget_next_details('a' * 64, 'bad')
        self.assertEqual(self.session.calls, [])
        ref = self.source()
        other = self.library.widget_continue_sources()['items'][0]['ref']
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_next(other)
        self.preferences.clear_all()
        with self.assertRaises((AuthError, ApiError)):
            self.library.widget_next(ref)


if __name__ == '__main__':
    unittest.main()
