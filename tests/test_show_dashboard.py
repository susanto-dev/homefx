"""Selected show summaries against synthetic series and temporary preferences."""
from datetime import datetime, timezone
from itertools import permutations
import tempfile
import unittest
from unittest.mock import patch

from test_selected_series import SeriesSession
from test_trakt_show_progress import NOW, row
from resources.lib import trakt_views
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_library import Library, MemoryCache
from resources.lib.trakt_preferences import AccountPreferences, PreferencesError


class DashboardSummaryTests(unittest.TestCase):
    def test_one_series_validation_for_tied_pauses_and_upcoming_episodes(self):
        episodes = [row(2, 1, progress=65, pause=NOW), row(1, 3, progress=20, pause=NOW),
                    row(3, 1, status='upcoming'), row(2, 2, watched=None, status='upcoming'),
                    row(1, 1, watched=None), row(1, 2), row(0, 1, progress=50, pause=NOW)]
        with patch.object(trakt_views, '_series_rows', wraps=trakt_views._series_rows) as validate:
            summary = trakt_views.show_dashboard(episodes)
        validate.assert_called_once_with(episodes)
        self.assertEqual(summary['next_code'], 'S01E02')
        self.assertEqual((summary['aired_count'], summary['remaining_count']), (4, 3))
        self.assertEqual((summary['paused_count'], summary['upcoming_count']), (2, 2))
        self.assertEqual(summary['latest_pause'], dict(season=1, episode=3, last_played=NOW, progress=20))
        self.assertEqual(summary['first_upcoming'],
                         dict(season=2, episode=2, release_at=episodes[3]['release_at']))

    def test_highlights_match_full_views_for_ties_within_a_season_in_any_order(self):
        episodes = [row(1, 2, progress=30, pause=NOW), row(1, 1, progress=60, pause=NOW),
                    row(1, 4, status='upcoming'), row(1, 3, watched=None, status='upcoming')]
        for order in permutations(episodes):
            rows = list(order)
            summary = trakt_views.show_dashboard(rows)
            for choice, highlight in [('continue', 'latest_pause'), ('upcoming', 'first_upcoming')]:
                first = trakt_views.show_progress(rows, choice)[0]
                self.assertEqual(summary[highlight]['episode'], first['episode'])
            self.assertEqual(summary['next_code'], 'S01E01')

    def test_invalid_special_fails_even_when_a_regular_episode_is_available(self):
        with self.assertRaisesRegex(ApiError, 'invalid_progress'):
            trakt_views.show_dashboard([row(1, 1), row(0, 1, progress=101)])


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
                                           'dashboard_current', 'dashboard_upcoming', 'dashboard_paused',
                          'dashboard_unknown_watch', 'dashboard_no_aired'])
        episode_sources = self.library.widget_selected_sources()['items']
        self.assertEqual(len(episode_sources), 8)
        self.assertEqual(len(set(self.refs.values()) | {row['ref'] for row in episode_sources}), 16)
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

    def test_upcoming_uses_first_future_instant_then_story_order_with_stable_show_ties(self):
        self.session.members[2].extend([3, 4])
        early, later = '2026-01-01T01:00:01+01:00', '2026-01-01T00:00:02Z'
        self.session.air = {(1, 1): later, (1, 2): later, (2, 1): later, (2, 2): early,
                            (3, 1): early, (3, 2): later, (4, 1): '2026-01-01T00:00:00Z', (4, 2): None}
        self.session.watched.add((3, 1))
        self.session.unknown.add((2, 2))
        rows = self.rows('dashboard_upcoming')
        self.assertEqual([(r['trakt_id'], r['first_upcoming']['episode'], r['upcoming_count']) for r in rows],
                         [(2, 2, 2), (1, 1, 2), (3, 2, 1)])
        self.assertEqual(rows[0]['first_upcoming']['release_at'].isoformat(), '2026-01-01T00:00:01+00:00')
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertEqual([r['trakt_id'] for r in self.rows('dashboard_no_aired')], [1, 2, 3])
        self.assertEqual(self.rows('dashboard_unknown_watch'), [])

    def test_pause_order_excludes_watched_future_and_missing_evidence(self):
        self.session.members[2].extend([3, 4, 5])
        self.session.watched.add((3, 1))
        self.session.unknown.add((3, 2))
        self.session.air[(4, 1)] = '2027-01-01T00:00:00Z'
        for show, number, day in [(1, 1, 1), (2, 1, 1), (2, 2, 2), (3, 1, 3),
                                  (3, 2, 4), (4, 1, 5), (5, 1, 1), (4, 2, 6)]:
            self.session.pause(show, number, '2025-01-0' + str(day))
        del self.session.pauses[-1]['paused_at']
        rows = self.rows('dashboard_paused')
        self.assertEqual([(r['trakt_id'], r['latest_pause']['episode'], r['paused_count']) for r in rows],
                         [(2, 2, 2), (1, 1, 1), (5, 1, 1)])
        self.assertEqual([r['trakt_id'] for r in self.rows('dashboard_unknown_watch')], [3])

    def test_missing_watch_evidence_can_overlap_started_but_not_no_aired(self):
        self.session.count = 3
        self.session.watched.add((1, 1))
        self.session.unknown.add((1, 2))
        self.session.air = {(2, n): None for n in (1, 2, 3)}
        rows = self.rows('dashboard_unknown_watch')
        self.assertEqual([(r['trakt_id'], r['progress_state']) for r in rows], [(1, 'started')])
        self.assertEqual([r['trakt_id'] for r in self.rows('dashboard_no_aired')], [2])
        self.assertEqual(self.rows('dashboard_upcoming'), [])

    def test_new_feed_links_are_scoped_and_account_selection_changes_fail_closed(self):
        self.session.air[(1, 2)] = '2027-01-01T00:00:00Z'
        self.session.pause(1, 1, '2025-01-01')
        future = self.rows('dashboard_upcoming')[0]['item_ref']
        feed = 'dashboard_paused'
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_feed_seasons(feed, self.refs[feed], future)
        def deselect(operation):
            if operation == 'paused':
                self.preferences.save('synthetic-1', ['trakt-list:2'])
        self.session.hook = deselect
        self.session.calls.clear()
        with self.assertRaises(PreferencesError):
            self.rows(feed)
        self.assertNotIn(('show_seasons', 1), self.session.calls)
        def switch(operation):
            if operation == 'show_progress':
                self.session.generation += 1
        self.session.hook = switch
        with self.assertRaises(AuthError):
            self.rows('dashboard_unknown_watch')

    def test_dashboard_uses_latest_event_before_filtering_and_rejects_future_pauses(self):
        self.session.pause(1, 1, '2025-01-01')
        old = self.session.pauses[0]
        for progress in (0, 100):
            recent = dict(old, progress=progress, paused_at='2025-12-01T00:00:00Z')
            for self.session.pauses in ([old, recent], [recent, old]):
                self.assertEqual(self.rows('dashboard_paused'), [])
                self.assertEqual(self.rows()[0]['progress_state'], 'new')
        for invalid in (dict(old, paused_at='2027-01-01T00:00:00Z'), dict(old, paused_at='bad'),
                        dict(old, progress=0)):
            self.session.pauses = [old, invalid]
            with self.assertRaises(ApiError):
                self.rows('dashboard_paused')

    def test_conflicting_old_events_fail_regardless_of_response_order(self):
        self.session.pause(1, 1, '2025-01-01')
        old = self.session.pauses[0]
        conflict = dict(old, paused_at='2025-01-01T03:00:00+03:00', progress=100)
        newer = dict(old, paused_at='2025-02-01T00:00:00Z')
        for order in permutations([old, conflict, newer]):
            self.session.pauses = list(order)
            with self.assertRaisesRegex(ApiError, 'conflicting_progress'):
                self.rows('dashboard_paused')
