"""Selected episode feeds use temporary preferences and fabricated session reads."""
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


class SeriesSession:
    def __init__(self):
        self.calls = []
        self.generation = 1
        self.hook = lambda operation: None
        self.members = {1: [2, 1], 2: [1]}
        self.air = {}
        self.unknown = set()
        self.watched = set()
        self.pauses = []
        self.count = 2
        self.ids = {}

    def cache_key(self):
        return self.generation

    def assert_current(self, generation):
        if generation != self.generation:
            raise AuthError('session_changed')

    def read(self, operation, *args):
        self.calls.append((operation, *args))
        self.hook(operation)
        if operation == 'settings':
            return {'user': {'ids': {'uuid': f'synthetic-{self.generation}'}}}
        if operation == 'lists':
            return [ListRef(i, 'me', f'List {i}', True) for i in self.members]
        if operation == 'list_items':
            return [{'type': 'show', 'show': {'ids': {'trakt': i}, 'title': f'Show {i}'}}
                    for i in self.members[args[1]]]
        if operation == 'paused':
            return self.pauses
        show = args[0]
        if operation == 'show_seasons':
            return {'show_id': show, 'seasons': [{'number': 1, 'ids': {'trakt': show * 100},
                                                 'episode_count': self.count}]}
        if operation == 'season_episodes':
            return {'show_id': show, 'episodes': [
                {'number': i, 'season': 1, 'title': f'Episode {i}',
                 'ids': {'trakt': self.ids.get((show, i), show * 10000 + i)},
                 'first_aired': self.air.get((show, i), '2020-01-01T00:00:00Z')}
                for i in range(1, self.count + 1)]}
        if operation == 'show_progress':
            return {'show_id': show, 'progress': {'seasons': [{'number': 1, 'episodes': [
                {'number': i, 'completed': (show, i) in self.watched}
                for i in range(1, self.count + 1) if (show, i) not in self.unknown]}]}}
        raise AssertionError('Unexpected service read')

    def pause(self, show, episode, date):
        self.pauses.append({'type': 'episode', 'show': {'ids': {'trakt': show}},
                            'episode': {'ids': {'trakt': show * 10000 + episode}},
                            'progress': 40, 'paused_at': date + 'T00:00:00Z'})


class SelectedSeriesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.preferences = AccountPreferences(temp.name)
        self.session = SeriesSession()
        self.choose(1, 2)
        self.library = self.reopen()
        self.refs = {row['feed']: row['ref'] for row in self.library.widget_selected_sources()['items']}
        clock = patch.object(trakt_views, '_now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
        clock.start()
        self.addCleanup(clock.stop)

    def reopen(self):
        return Library(self.session, preferences=self.preferences, cache=MemoryCache(ttl=0))

    def choose(self, *ids):
        self.preferences.save('synthetic-1', [f'trakt-list:{i}' for i in ids])

    def rows(self, feed):
        return self.library.widget_selected_episodes(feed, self.refs[feed])['items']

    def test_sources_and_saved_next_links(self):
        self.assertEqual(self.session.calls, [('settings',)])
        self.assertEqual(list(self.refs), ['selected_continue', 'next', 'selected_upcoming', 'selected_unwatched'])
        self.assertEqual(len(set(self.refs.values())), 4)
        self.assertEqual(self.refs['next'], self.library.widget_next_sources()['items'][0]['ref'])
        legacy = self.library.widget_next(self.refs['next'])['items']
        self.library = self.reopen()
        self.assertEqual(self.rows('next'), legacy)
        self.assertEqual([r['trakt_id'] for r in legacy], [10001, 20001])
        self.assertEqual(self.library.widget_selected_details(
            'next', self.refs['next'], legacy[0]['item_ref'])['items'], legacy[:1])

    def test_global_pause_and_air_order_deduplicate_and_use_one_snapshot(self):
        self.session.pause(1, 2, '2024-01-01')
        self.session.pause(2, 2, '2025-01-01')
        self.session.air[1, 2] = '2023-01-01T00:00:00Z'
        self.session.air[2, 1] = '2024-01-01T00:00:00Z'
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_continue')], [20002, 10002])
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertEqual(self.session.calls.count(('show_seasons', 1)), 1)
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_unwatched')],
                         [10002, 20002, 20001, 10001])
        self.session.watched.add((2, 2))
        self.session.unknown.add((1, 2))
        self.assertEqual(self.rows('selected_continue'), [])

    def test_upcoming_keeps_unknown_status_skips_watched_and_requires_future_date(self):
        self.session.air = {(1, 1): '2031-01-01T00:00:00Z', (1, 2): '2032-01-01T00:00:00Z',
                            (2, 1): '2030-01-01T00:00:00Z', (2, 2): None}
        self.session.unknown.add((2, 1))
        self.session.watched.add((1, 2))
        rows = self.rows('selected_upcoming')
        self.assertEqual([r['trakt_id'] for r in rows], [20001, 10001])
        self.assertIsNone(rows[0]['watched'])
        self.assertEqual(self.rows('selected_unwatched'), [])

    def test_page_scoped_refs_and_nested_details_recheck_current_membership(self):
        self.session.count = 11
        feed = 'selected_unwatched'
        ref = self.refs[feed]
        with patch.object(self.preferences, 'widget_feed_item_refs',
                          wraps=self.preferences.widget_feed_item_refs) as issue:
            page = self.library.widget_selected_page(feed, ref, 2)
            self.assertEqual(page['total_items'], 22)
            self.assertEqual(issue.call_args.args[2], [('episode', 20010), ('episode', 20011)])
        item = page['items'][0]['item_ref']
        self.session.watched.update({(1, 1), (1, 2)})
        self.library = self.reopen()
        self.assertEqual(self.library.widget_selected_details(feed, ref, item)['items'], page['items'][:1])
        self.assertEqual(self.library.widget_feed_seasons(feed, ref, item)['items'][0]['season'], 1)
        self.session.watched.add((2, 10))
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_feed_seasons(feed, ref, item)

    def test_feed_and_reference_boundaries(self):
        ref = self.refs['selected_continue']
        for feed in (None, [], True, 'continue', 'calendar', 'combined_movies'):
            with self.assertRaisesRegex(ApiError, 'invalid_feed'):
                self.library.widget_selected_episodes(feed, ref)
        for page in (0, True, 501, None):
            with self.assertRaisesRegex(ApiError, 'invalid_page'):
                self.library.widget_selected_page('selected_continue', ref, page)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_selected_episodes('selected_upcoming', ref)
        self.assertEqual(self.session.calls, [('settings',)])
        self.session.pause(1, 1, '2025-01-01')
        item = self.rows('selected_continue')[0]['item_ref']
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_selected_details('next', self.refs['next'], item)
        epoch, _ = self.preferences.snapshot('synthetic-1')
        with self.assertRaises(PreferencesError):
            self.preferences.widget_feed_item_refs('synthetic-1', 'selected_continue', [('movie', 1)], epoch)

    def test_aggregate_limits_and_full_validation_before_paging(self):
        self.session.count = 2500
        self.assertEqual(len(self.rows('selected_unwatched')), 5000)
        self.session.ids[1, 2500] = 22500
        with self.assertRaisesRegex(ApiError, 'duplicate_metadata'):
            self.library.widget_selected_page('selected_continue', self.refs['selected_continue'], 1)
        self.session.count += 1
        with self.assertRaisesRegex(ApiError, 'selected_series_limit'):
            self.rows('selected_upcoming')
        self.session.members[1] = list(range(1, 12))
        with self.assertRaisesRegex(ApiError, 'selected_series_limit'):
            self.rows('selected_continue')
        self.session.members.update({3: [], 4: [], 5: [], 6: []})
        self.choose(1, 2, 3, 4, 5, 6)
        with self.assertRaisesRegex(ApiError, 'selected_series_limit'):
            self.rows('selected_unwatched')

    def test_missing_pause_snapshot_does_not_trigger_per_show_retries(self):
        self.session.pauses = None
        with self.assertRaisesRegex(ApiError, 'invalid_progress'):
            self.rows('selected_continue')
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertFalse(any(call[0] == 'show_seasons' for call in self.session.calls))

    def test_changed_selection_and_account_invalidate_results(self):
        result = self.library.widget_selected_episodes('selected_unwatched', self.refs['selected_unwatched'])
        self.choose(1)
        with self.assertRaises(PreferencesError):
            result['guard']()
        self.session.hook = lambda op: self.choose(2) if op == 'lists' else None
        with self.assertRaises(PreferencesError):
            self.rows('selected_continue')
        def switch(op):
            if op == 'season_episodes':
                self.session.generation += 1
        self.session.hook = switch
        with self.assertRaises(AuthError):
            self.rows('selected_unwatched')
        self.assertEqual(self.session.calls[-1][0], 'season_episodes')
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.rows('selected_unwatched')
