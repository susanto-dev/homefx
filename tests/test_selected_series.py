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
        self.assertEqual(list(self.refs), ['selected_continue', 'next', 'selected_upcoming', 'selected_unwatched',
                         'selected_recent_7', 'selected_recent_30', 'selected_upcoming_7', 'selected_today'])
        self.assertEqual(len(set(self.refs.values())), 8)
        self.assertEqual(self.refs['next'], self.library.widget_next_sources()['items'][0]['ref'])
        legacy = self.library.widget_next(self.refs['next'])['items']
        self.library = self.reopen()
        self.assertEqual(self.rows('next'), legacy)
        self.assertEqual([r['trakt_id'] for r in legacy], [10001, 20001])
        self.assertEqual(self.library.widget_selected_details(
            'next', self.refs['next'], legacy[0]['item_ref'])['items'], legacy[:1])

    def test_mixed_lists_validate_all_titles_but_only_project_selected_shows(self):
        available = {i: ListRef(i, 'me', f'List {i}', True) for i in range(1, 6)}
        movies = [{'type': 'movie', 'movie': {'ids': {'trakt': i}, 'title': f'Movie {i}',
                   'year': 2025, 'released': '2025-01-01'}} for i in range(1, 1999)]
        sources = {i: movies + [{'type': 'show', 'show': {'ids': {'trakt': j}, 'title': f'Show {j}',
                   'year': 2025, 'first_aired': '2025-01-01T00:00:00Z'}} for j in (2*i-1, 2*i)]
                   for i in available}
        reads = []

        def read(operation, owner, key):
            reads.append((operation, owner, key))
            return sources[key]

        def select():
            return Library._selected_shows(list(available), available, read, trakt_views._now(None),
                                           10, 'selected_limit')

        with patch.object(trakt_views, '_stamp', wraps=trakt_views._stamp) as parse_date:
            shows, unsupported = select()
            self.assertEqual(parse_date.call_count, 10)
        self.assertEqual(reads, [('list_items', 'me', i) for i in available])
        self.assertEqual(list(shows), list(range(1, 11)))
        self.assertEqual(unsupported, 0)
        for invalid in (movies[0], {'type': 'movie', 'movie': {'ids': {'trakt': 1999},
                                                               'title': 'Movie', 'year': True}}):
            sources[5][-1] = invalid
            with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
                select()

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

    def test_conflicting_episode_pauses_cannot_restore_an_older_partial(self):
        self.session.pause(1, 1, '2024-01-01')
        old = self.session.pauses[0]
        old['episode'].update(season=1, number=1)
        latest = dict(old, progress=100, paused_at='2025-01-01T00:00:00Z')
        for change in (
                {'show': {'ids': {'trakt': 2}}, 'episode': {'ids': {'trakt': 10001}}},
                {'episode': dict(old['episode'], ids={'trakt': 999})},
                {'episode': dict(old['episode'], number=2)}):
            conflict = dict(latest, **change)
            for events in ([old, conflict], [conflict, old]):
                self.session.pauses = events
                with self.subTest(events=events), self.assertRaisesRegex(ApiError, 'mismatched_show'):
                    self.rows('selected_continue')
        self.assertFalse(any(call[0] == 'show_seasons' for call in self.session.calls))

        # A clean reread can include a movie with the same numeric ID and
        # an episode record without optional coordinates.
        movie = dict(type='movie', movie={'ids': {'trakt': 10001}}, progress=100,
                     paused_at=old['paused_at'])
        self.session.pauses = [movie, old, dict(old, episode={'ids': {'trakt': 10001}})]
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_continue')], [10001])
        self.session.pauses.append(latest)
        self.assertEqual(self.rows('selected_continue'), [])

    def test_metadata_must_agree_with_pause_identity_before_filtering(self):
        self.session.pause(1, 1, '2024-01-01')
        old, = self.session.pauses
        sparse = dict(old, paused_at='2025-01-01T00:00:00Z')
        wrong_number = dict(old, episode=dict(old['episode'], season=1, number=2))
        wrong_id = dict(old, episode={'ids': {'trakt': 999}, 'season': 1, 'number': 1})
        for events in ([wrong_number, sparse], [sparse, wrong_number],
                       [dict(wrong_id, progress=100)], [dict(wrong_id, paused_at=None)]):
            self.session.pauses = events
            with self.subTest(events=events), self.assertRaisesRegex(ApiError, 'mismatched_show'):
                self.rows('selected_upcoming')
        self.session.pauses = [sparse]
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_continue')], [10001])

    def test_sparse_pause_coordinates_survive_overlapping_snapshots(self):
        self.session.pause(1, 1, '2024-01-01')
        pause, = self.session.pauses
        season = dict(pause, episode=dict(pause['episode'], season=1))
        number = dict(pause, episode=dict(pause['episode'], number=1))
        reset = dict(pause, paused_at='2025-01-01T00:00:00Z', progress=0)
        for conflicting in (dict(reset, episode=dict(pause['episode'], season=2)),
                            dict(reset, episode=dict(pause['episode'], number=2)),
                            dict(reset, episode={'ids': {'trakt': 999}, 'season': 1, 'number': 1})):
            for events in ([season, number, conflicting], [conflicting, number, season]):
                self.session.pauses = events
                self.session.calls.clear()
                with self.assertRaisesRegex(ApiError, 'mismatched_show'):
                    self.rows('selected_continue')
                self.assertFalse(any(call[0] == 'show_seasons' for call in self.session.calls))
        self.session.pauses = [season, number]
        self.assertEqual([row['trakt_id'] for row in self.rows('selected_continue')], [10001])
        self.session.pauses.append(reset)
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

    def test_page_and_detail_bind_show_metadata_only_to_returned_episodes(self):
        self.session.count = 12
        feed = 'selected_unwatched'
        ref = self.refs[feed]
        rows = self.rows(feed)
        for detail in (False, True):
            with self.subTest(detail=detail):
                library = self.reopen()
                with patch.object(library, '_with_show_identity', wraps=library._with_show_identity) as bind:
                    if detail:
                        result = library.widget_selected_details(feed, ref, rows[-1]['item_ref'])
                    else:
                        result = library.widget_selected_page(feed, ref, 2)
                    self.assertEqual(result['items'], rows[-1:] if detail else rows[20:])
                    self.assertEqual(sum(len(call.args[0]) for call in bind.call_args_list),
                                     len(result['items']))

        # Even an off-page conflict in another show must invalidate the detail.
        self.session.ids[(1, 1)] = 20001
        with self.assertRaisesRegex(ApiError, 'duplicate_metadata'):
            self.reopen().widget_selected_details(feed, ref, rows[-1]['item_ref'])

    def test_detail_checks_one_locator_batch_and_restores_only_its_show_for_browsing(self):
        self.session.count = 3
        self.session.watched.add((1, 2))
        self.session.pause(1, 3, '2025-12-24')
        read = self.session.read

        def nullable_title(operation, *args):
            result = read(operation, *args)
            if operation == 'season_episodes' and args[0] == 1:
                result['episodes'][2]['title'] = None
            return result

        feed = 'selected_unwatched'
        ref = self.refs[feed]
        with patch.object(self.session, 'read', nullable_title):
            saved = self.rows(feed)[0]
            self.assertTrue(saved['title_unknown'])
            for nested in (False, True):
                self.session.calls.clear()
                with patch.object(self.preferences, 'widget_feed_item_refs',
                                  wraps=self.preferences.widget_feed_item_refs) as issue:
                    if nested:
                        items = self.library.widget_feed_episodes(feed, ref, saved['item_ref'], 1)['items']
                        # The watched episode is absent from the feed but present in its folder.
                        self.assertEqual([r['trakt_id'] for r in items], [10001, 10002, 10003])
                        self.assertTrue(items[1]['watched'])
                        self.assertNotIn('title_unknown', items[0])
                        self.assertEqual(dict(items[-1], item_ref=saved['item_ref']), saved)
                    else:
                        details = self.library.widget_selected_details(feed, ref, saved['item_ref'])
                        self.assertEqual(details['items'], [saved])
                    issue.assert_called_once()
                    self.assertCountEqual(issue.call_args.args[2], [('episode', ident) for ident in
                                                                  (20001, 20002, 20003, 10001, 10003)])
                    for show in (1, 2):
                        self.assertEqual(self.session.calls.count(('show_progress', show, False)), 1)

    def test_pages_keep_global_order_and_counts_when_each_show_overflows_a_page(self):
        self.session.count = 90
        for show in (1, 2):
            for episode in range(1, self.session.count + 1):
                # Interleave shows and leave many ties in both directions.
                if episode % 2:
                    self.session.air[show, episode] = f'2025-12-{26 + episode % 6}T12:00:00Z'
                    self.session.pause(show, episode, f'2025-12-{26 + (episode * 5) % 6}')
                else:
                    self.session.air[show, episode] = f'2026-01-01T{1 + episode % 8:02d}:00:00Z'
        self.session.watched.add((1, 89))
        self.session.unknown.add((2, 88))
        for feed in ('selected_continue', 'selected_unwatched', 'selected_recent_7',
                     'selected_upcoming', 'selected_upcoming_7', 'selected_today'):
            with self.subTest(feed=feed):
                expected = self.rows(feed)
                self.assertGreater(len(expected), 80)
                ref = self.refs[feed]
                for page in (1, 2, 5):
                    result = self.library.widget_selected_page(feed, ref, page)
                    self.assertEqual((result['total_items'], result['page_count']), (len(expected), 5))
                    self.assertEqual(result['items'], expected[(page - 1) * 20:page * 20])
                with self.assertRaisesRegex(ApiError, 'page_unavailable'):
                    self.library.widget_selected_page(feed, ref, 6)

    def test_first_page_bounds_merged_candidates_but_checks_discarded_ids(self):
        self.session.count = 100
        feed = 'selected_unwatched'
        ref = self.refs[feed]
        merged = []
        sort = self.library._sort_selected_rows

        def observe(name, rows):
            if len({row['show_id'] for row in rows}) > 1:
                merged.append(len(rows))
            sort(name, rows)

        with patch.object(self.library, '_sort_selected_rows', observe):
            result = self.library.widget_selected_page(feed, ref, 1)
        self.assertEqual(result['total_items'], 200)
        self.assertEqual(merged, [40])
        # A duplicate in the final show collides with an off-page episode
        # from the first. Neither row belongs on page one.
        self.session.ids[1, 100] = 20100
        with self.assertRaisesRegex(ApiError, 'duplicate_metadata'):
            self.library.widget_selected_page(feed, ref, 1)
        self.assertIsNone(self.library._generation)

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

    def test_episode_and_dashboard_list_limit_precedes_remote_discovery(self):
        dashboard = self.library.widget_dashboard_sources()['items'][0]
        self.choose(1, 2, 3, 4, 5, 6)
        for feed, ref in (('selected_unwatched', self.refs['selected_unwatched']),
                          (dashboard['feed'], dashboard['ref'])):
            with self.subTest(feed=feed):
                self.session.calls.clear()
                with self.assertRaisesRegex(ApiError, 'selected_series_limit'):
                    self.reopen().widget_selected_page(feed, ref, 1)
                self.assertEqual(self.session.calls, [('settings',)])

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

    def test_reordering_during_a_season_read_stops_before_progress(self):
        self.session.hook = lambda op: self.choose(2, 1) if op == 'season_episodes' else None
        with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
            self.rows('selected_unwatched')
        self.assertEqual(self.session.calls[-1][0], 'season_episodes')
        self.assertIsNone(self.library._generation)

    def test_account_switch_during_guard_snapshot_rejects_even_identical_selection(self):
        guard = self.library.widget_next(self.refs['next'])['guard']
        self.preferences.save('synthetic-2', ['trakt-list:1', 'trakt-list:2'])
        snapshot = self.preferences.widget_selection_snapshot

        def replace(*args):
            pinned = snapshot(*args)
            self.session.generation += 1
            return pinned

        with patch.object(self.preferences, 'widget_selection_snapshot', replace):
            with self.assertRaisesRegex(AuthError, 'session_changed'):
                guard()
        self.assertIsNone(self.library._generation)
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.reopen().widget_next(self.refs['next'])
        self.assertEqual(self.session.calls, [('settings',)])

    def test_recent_windows_exclude_lower_edge_include_now_and_sort_newest_before_paused(self):
        self.session.count = 4
        self.session.air = {(1, 1): '2025-12-25T00:00:00Z', (1, 2): '2025-12-25T00:00:00.001Z',
                            (1, 3): '2025-12-02T01:00:00+01:00', (1, 4): '2025-12-02T00:00:01Z',
                            (2, 1): '2026-01-01T00:00:00Z', (2, 2): '2025-12-31T23:00:00Z',
                            (2, 3): '2025-12-31T23:00:00Z', (2, 4): None}
        self.session.pause(1, 2, '2025-12-26')
        self.session.watched.add((2, 2))
        self.session.unknown.add((2, 3))
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_recent_7')], [20001, 10002])
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_recent_30')], [20001, 10002, 10001, 10004])
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_today')], [20001])
        self.assertEqual(self.rows('selected_upcoming_7'), [])

    def test_future_window_and_today_treat_unknown_according_to_air_instant(self):
        self.session.count = 5
        self.session.air = {(1, 1): '2026-01-08T00:00:00Z', (1, 2): '2026-01-08T00:00:00.001Z',
                            (1, 3): '2026-01-02T00:59:59+01:00', (1, 4): '2026-01-02T00:00:00Z',
                            (1, 5): '2026-01-01T00:00:00Z', (2, 1): '2026-01-01T23:59:59Z',
                            (2, 2): '2026-01-01T10:00:00Z', (2, 3): '2026-01-01T00:00:00Z'}
        self.session.unknown.update({(1, 5), (1, 3)})
        self.session.watched.add((2, 2))
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_today')], [20003, 10003, 20001])
        self.assertEqual([r['trakt_id'] for r in self.rows('selected_upcoming_7')], [10003, 20001, 10004, 10001])
        with patch.object(trakt_views, '_now', return_value=datetime(2026, 1, 1, 23, 59, 59, tzinfo=timezone.utc)):
            self.assertEqual([r['trakt_id'] for r in self.rows('selected_today')], [20003, 20001])

    def test_episode_windows_do_not_share_locators_and_recheck_watch_evidence(self):
        self.session.air[1, 1] = '2025-12-31T01:00:00Z'
        feed = 'selected_recent_7'
        item = self.rows(feed)[0]['item_ref']
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_selected_details('selected_recent_30', self.refs['selected_recent_30'], item)
        self.session.watched.add((1, 1))
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_feed_seasons(feed, self.refs[feed], item)
        self.session.watched.clear()
        self.session.generation += 1
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_selected_details(feed, self.refs[feed], item)
        self.assertEqual(self.session.calls, [('settings',)])

    def test_newest_dated_event_controls_continue_next_and_nested_season_progress(self):
        self.session.pause(1, 1, '2025-01-01')
        old = self.session.pauses[0]
        self.session.air[2, 1] = '2025-12-31T00:00:00Z'
        saved = self.rows('selected_continue')[0]['item_ref']
        for progress in (0, 100):
            newer = dict(old, progress=progress, paused_at='2025-12-01T00:00:00Z')
            for self.session.pauses in ([old, newer], [newer, old]):
                self.assertEqual(self.rows('selected_continue'), [])
                next_rows = self.rows('next')
                self.assertEqual([r['show_trakt_id'] for r in next_rows], [2, 1])
                self.session.calls.clear()
                nested = self.library.widget_feed_episodes('next', self.refs['next'], next_rows[1]['item_ref'], 1)
                self.assertEqual(nested['items'][0]['progress'], 0)
                self.assertEqual(self.session.calls.count(('paused',)), 1)
                self.assertEqual(self.session.calls.count(('show_progress', 1, False)), 1)
                with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                    self.library.widget_feed_seasons('selected_continue', self.refs['selected_continue'], saved)
        for invalid in (dict(old, progress=60), dict(old, paused_at='2027-01-01T00:00:00Z')):
            self.session.pauses = [old, invalid]
            for feed in ('selected_continue', 'selected_recent_7', 'next'):
                with self.assertRaises(ApiError):
                    self.rows(feed)
