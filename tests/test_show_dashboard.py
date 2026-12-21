"""Selected show summaries against synthetic series and temporary preferences."""
from datetime import datetime, timezone
import tempfile
import unittest
from unittest.mock import patch

from test_selected_series import SeriesSession
from resources.lib import trakt_views
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_library import Library, MemoryCache
from resources.lib.trakt_preferences import AccountPreferences, PreferencesError


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.preferences = AccountPreferences(temp.name)
        self.preferences.save('synthetic-1', ['trakt-list:1', 'trakt-list:2'])
        self.session = SeriesSession()
        self.library = self.reopen()
        self.sources = self.library.widget_dashboard_sources()
        self.refs = {row['feed']: row['ref'] for row in self.sources['items']}
        clock = patch.object(trakt_views, '_now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
        clock.start()
        self.addCleanup(clock.stop)

    def reopen(self):
        return Library(self.session, preferences=self.preferences, cache=MemoryCache(ttl=0))

    def rows(self, feed='dashboard_all'):
        return self.library.widget_selected_episodes(feed, self.refs[feed])['items']

    def test_sources_are_distinct_guarded_and_do_not_read_lists_or_history(self):
        self.assertEqual(list(self.refs), ['dashboard_all', 'dashboard_started', 'dashboard_new',
                                           'dashboard_current'])
        episode_sources = self.library.widget_selected_sources()['items']
        self.assertEqual(len(episode_sources), 4)
        self.assertEqual(len(set(self.refs.values()) | {row['ref'] for row in episode_sources}), 8)
        self.assertEqual(self.session.calls, [('settings',)])
        self.session.generation += 1
        with self.assertRaises(AuthError):
            self.sources['guard']()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.rows()

    def test_dashboard_joins_once_per_show_and_filters_current_progress(self):
        self.session.members[1].extend([3, 4])
        self.session.watched.update({(1, 1), (2, 1), (2, 2)})
        self.session.pause(1, 1, '2025-01-01')
        self.session.pause(3, 2, '2025-01-01')
        rows = self.rows()
        self.assertEqual([r['trakt_id'] for r in rows], [1, 2, 3, 4])
        self.assertEqual([r['progress_state'] for r in rows], ['started', 'current', 'started', 'new'])
        self.assertEqual([r['next_code'] for r in rows], ['S01E02', '', 'S01E01', 'S01E01'])
        self.assertEqual([r['paused_count'] for r in rows], [0, 0, 1, 0])
        self.assertTrue(all(r['kind'] == 'show' and not r['playable'] for r in rows))
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        for i in range(1, 5):
            self.assertEqual(self.session.calls.count(('show_progress', i, False)), 1)
        for state, expected in [('started', [1, 3]), ('new', [4]), ('current', [2])]:
            self.assertEqual([r['trakt_id'] for r in self.rows('dashboard_' + state)], expected)

    def test_unknown_and_future_do_not_imply_completion(self):
        self.session.watched.add((1, 1))
        self.session.unknown.update({(1, 2), (2, 1)})
        self.session.air.update({(2, 1): '2030-01-01T12:00:00Z', (2, 2): None})
        rows = self.rows()
        self.assertEqual([(r['aired_count'], r['watched_count'], r['remaining_count'],
                           r['upcoming_count'], r['next_code'], r['progress_state']) for r in rows],
                         [(2, 1, 0, 0, '', 'unknown'), (0, 0, 0, 1, '', 'unknown')])
        for state in ('started', 'current', 'new'):
            self.assertEqual(self.rows('dashboard_' + state), [])

    def test_mixed_unknown_and_undated_partial_are_not_new(self):
        self.session.unknown.add((1, 1))
        self.session.pause(2, 1, '2025-01-01')
        del self.session.pauses[0]['paused_at']
        rows = self.rows()
        self.assertEqual([row['progress_state'] for row in rows], ['unknown', 'started'])
        self.assertEqual([row['paused_count'] for row in rows], [0, 0])
        self.assertEqual(self.rows('dashboard_new'), [])
        self.assertEqual(self.library.widget_selected_episodes('selected_continue',
            self.library.widget_selected_sources()['items'][0]['ref'])['items'], [])

    def test_casefold_order_then_identity_and_filter_bound_references(self):
        read = self.session.read
        def titled(operation, *args):
            rows = read(operation, *args)
            if operation == 'list_items':
                for entry in rows:
                    show = entry['show']
                    show['title'] = {1: 'beta', 2: 'Beta', 3: 'alpha'}[show['ids']['trakt']]
            return rows
        self.session.read = titled
        self.session.members[2].append(3)
        rows = self.rows()
        self.assertEqual([row['trakt_id'] for row in rows], [3, 1, 2])
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_selected_details('dashboard_new', self.refs['dashboard_new'], rows[0]['item_ref'])
        epoch, _ = self.preferences.snapshot('synthetic-1')
        for identities in ([('episode', 1)], [('show', i) for i in range(1, 12)]):
            with self.assertRaises(PreferencesError):
                self.preferences.widget_feed_item_refs('synthetic-1', 'dashboard_all', identities, epoch)

    def test_nested_episode_uses_same_snapshot_and_rechecks_membership_after_restart(self):
        feed = 'dashboard_new'
        item = self.rows(feed)[0]['item_ref']
        scope = (feed, self.refs[feed], item)
        self.library = self.reopen()
        self.assertEqual(self.library.widget_feed_seasons(*scope)['items'][0]['season'], 1)
        self.session.calls.clear()
        episode = self.library.widget_feed_episode_details(*scope, 1, 2)['items'][0]
        self.assertEqual((episode['show_trakt_id'], episode['episode']), (1, 2))
        self.assertEqual(self.session.calls.count(('show_progress', 1, False)), 1)
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.session.watched.add((1, 1))
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_feed_seasons(*scope)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_selected_details(*scope)

    def test_selection_changes_and_duplicate_episodes_discard_entire_view(self):
        result = self.library.widget_selected_episodes('dashboard_all', self.refs['dashboard_all'])
        self.preferences.save('synthetic-1', ['trakt-list:2'])
        with self.assertRaises(PreferencesError):
            result['guard']()
        self.assertEqual([row['trakt_id'] for row in self.rows()], [1])
        self.session.members[2].append(3)
        self.session.ids[3, 2] = 10002
        with self.assertRaisesRegex(ApiError, 'duplicate_metadata'):
            self.rows('dashboard_started')
        self.session.members[2] = list(range(1, 12))
        with self.assertRaisesRegex(ApiError, 'selected_series_limit'):
            self.rows()
