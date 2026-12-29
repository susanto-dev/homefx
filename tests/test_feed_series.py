"""Read-only feed episode navigation retains account and current source scope."""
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
from resources.lib.trakt_preferences import AccountPreferences

NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
FEEDS = ('continue', 'next', 'calendar')


class FeedSeriesSession:
    def __init__(self):
        self.generation, self.data_revision, self.account = 1, 0, 'synthetic-a'
        self.calls, self.responses, self.hook = [], {}, lambda key: None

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


class FeedSeriesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.profile = temporary.name
        self.preferences = AccountPreferences(self.profile)
        self.preferences.save('synthetic-a', ['trakt-list:1'])
        self.session = FeedSeriesSession()
        self.show = {'ids': {'trakt': 20, 'tmdb': 200}, 'title': 'Synthetic show'}
        self.episodes = [{'ids': {'trakt': 200 + number}, 'title': 'Synthetic episode',
                          'season': 1, 'number': number, 'first_aired': stamp}
                         for number, stamp in [(1, '2020-01-01T00:00:00Z'),
                                               (2, '2020-01-02T00:00:00Z'),
                                               (3, '2026-12-01T00:00:00Z')]]
        self.session.responses = {
            ('lists',): [ListRef(1, 'me', 'Synthetic list', True)],
            ('list_items', 'me', 1): [{'type': 'show', 'show': self.show}],
            ('show_seasons', 20): {'show_id': 20, 'seasons': [
                {'number': 1, 'ids': {'trakt': 2001}, 'episode_count': 3}]},
            ('season_episodes', 20, 1): {'show_id': 20, 'episodes': self.episodes},
            ('show_progress', 20, False): {'show_id': 20, 'progress': {'seasons': [
                {'number': 1, 'episodes': [{'number': 1, 'completed': False},
                                         {'number': 2, 'completed': True},
                                         {'number': 3, 'completed': False}]}]}},
            ('paused',): [{'type': 'episode', 'progress': 30, 'paused_at': '2020-01-03T00:00:00Z',
                          'show': self.show, 'episode': self.episodes[0]}],
            ('episode_details', 20, 1, 1): {'show_id': 20, 'episode': self.episodes[0]},
            ('calendar_shows', '2026-11-30', 7): {'start_date': '2026-11-30', 'days': 7,
                'entries': [{'first_aired': '2026-12-01T00:00:00Z', 'show': self.show,
                             'episode': self.episodes[2]}]},
        }
        clock = patch.object(trakt_views, '_now', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.library = self.reopen()

    def reopen(self):
        return Library(self.session, preferences=AccountPreferences(self.profile), cache=MemoryCache(ttl=0))

    def source(self, feed):
        ref = getattr(self.library, 'widget_' + feed + '_sources')()['items'][0]['ref']
        item = getattr(self.library, 'widget_' + feed)(ref)['items'][0]['item_ref']
        self.session.calls.clear()
        return ref, item

    def test_all_feeds_open_correct_regular_series_and_episode_filter(self):
        for feed in FEEDS:
            with self.subTest(feed=feed):
                ref, item = self.source(feed)
                seasons = self.library.widget_feed_seasons(feed, ref, item)['items']
                self.assertEqual([(row['season'], row['total'], row['watched']) for row in seasons], [(1, 3, 1)])
                rows = self.library.widget_feed_episodes(feed, ref, item, 1)['items']
                self.assertEqual([row['episode'] for row in rows], [1, 2, 3])
                self.assertEqual([row['watched'] for row in rows], [False, True, False])
                self.assertTrue(all(row['show_trakt_id'] == 20 and row['playable'] is False for row in rows))
                self.assertEqual(rows[0]['show_title'], 'Synthetic show')
                filtered = self.library.widget_feed_episodes(feed, ref, item, 1, 'aired_unwatched')['items']
                self.assertEqual([row['episode'] for row in filtered], [1])
                self.assertEqual(self.library.widget_feed_episode_details(feed, ref, item, 1, 2)['items'], [rows[1]])
                self.assertFalse(any(key[0] == 'season_episodes' and key[1] != 20 for key in self.session.calls))

    def test_episode_directory_binds_show_and_flags_without_modifying_progress_rows(self):
        for feed in FEEDS:
            with self.subTest(feed=feed):
                ref, item = self.source(feed)
                with patch.object(self.library, '_with_show_identity', wraps=Library._with_show_identity) as bind:
                    rows = self.library.widget_feed_episodes(feed, ref, item, 1)['items']
                originals = bind.call_args.args[0]
                self.assertEqual(len(originals), len(rows))
                for original, row in zip(originals, rows, strict=True):
                    self.assertNotIn('show_trakt_id', original)
                    self.assertNotIn('playable', original)
                    self.assertEqual(row['show_trakt_id'], 20)
                    self.assertIs(row['playable'], False)

    def test_continue_season_link_survives_missing_or_renamed_series_title(self):
        ref, item = self.source('continue')
        show = {'ids': {'trakt': 20}}
        self.session.responses[('paused',)][0]['show'] = show
        rows = self.library.widget_feed_episodes('continue', ref, item, 1)['items']
        self.assertNotIn('show_title', rows[0])
        show['title'] = 'Renamed'
        renamed = self.library.widget_feed_episodes('continue', ref, item, 1)['items']
        self.assertEqual(renamed, [dict(row, show_title='Renamed') for row in rows])
        self.assertFalse(any(key[0] in {'lists', 'list_items'} for key in self.session.calls))

    def test_account_feeds_need_no_list_selection_and_leave_choices_unchanged(self):
        self.preferences.save('synthetic-a', [])
        self.library = self.reopen()
        for feed in ('continue', 'calendar'):
            ref, item = self.source(feed)
            result = self.library.widget_feed_seasons(feed, ref, item)
            self.assertEqual(len(result['items']), 1)
            self.assertFalse(any(key[0] in {'lists', 'list_items'} for key in self.session.calls))
            self.assertEqual(self.preferences.load('synthetic-a'), [])

    def test_invalid_feed_reference_season_filter_and_episode_do_not_read(self):
        for feed in (None, True, 'calendar\n', 'other'):
            with self.assertRaises(ApiError):
                self.library.widget_feed_seasons(feed, 'a' * 64, 'b' * 64)
        for ref, item in [(None, 'b' * 64), ('a' * 64, 'private'), ('A' * 64, 'b' * 64)]:
            with self.assertRaises(ApiError):
                self.library.widget_feed_seasons('continue', ref, item)
        for season in (0, -1, True, '1', 10001):
            with self.assertRaises(ApiError):
                self.library.widget_feed_episodes('continue', 'a' * 64, 'b' * 64, season)
        for selection in (None, True, 'unfinished'):
            with self.assertRaises(ApiError):
                self.library.widget_feed_episodes('continue', 'a' * 64, 'b' * 64, 1, selection)
        for episode in (0, True, '1', 10001):
            with self.assertRaises(ApiError):
                self.library.widget_feed_episode_details('continue', 'a' * 64, 'b' * 64, 1, episode)
        self.assertEqual(self.session.calls, [])

    def test_cross_feed_and_account_references_are_not_show_identifiers(self):
        refs = {feed: self.source(feed) for feed in FEEDS}
        for feed in FEEDS:
            other = 'calendar' if feed != 'calendar' else 'continue'
            for ref, item in (refs[other], (refs[feed][0], refs[other][1])):
                with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                    self.reopen().widget_feed_seasons(feed, ref, item)
        self.session.account = 'synthetic-b'
        self.session.generation += 1
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.reopen().widget_feed_seasons('continue', *refs['continue'])
        self.assertEqual(self.session.calls, [('settings',)])

    def test_movie_continue_member_cannot_be_browsed_as_a_show(self):
        self.session.responses[('paused',)] = [{'type': 'movie', 'progress': 30,
            'paused_at': '2020-01-03T00:00:00Z', 'movie': {'ids': {'trakt': 5}}}]
        self.session.responses[('watched_movies',)] = ()
        self.session.responses[('movie_details', 5)] = {'ids': {'trakt': 5}, 'title': 'Synthetic movie',
                                                      'released': '2020-01-01'}
        ref, item = self.source('continue')
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_feed_seasons('continue', ref, item)
        self.assertFalse(any(key[0] in {'show_seasons', 'season_episodes'} for key in self.session.calls))

    def test_removed_source_pause_next_candidate_or_calendar_entry_invalidates_links(self):
        for feed in FEEDS:
            with self.subTest(feed=feed):
                self.setUp()
                ref, item = self.source(feed)
                if feed == 'continue':
                    self.session.responses[('paused',)] = []
                elif feed == 'next':
                    self.preferences.save('synthetic-a', [])
                else:
                    self.session.responses[('calendar_shows', '2026-11-30', 7)]['entries'] = []
                with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                    self.reopen().widget_feed_episodes(feed, ref, item, 1)
                self.assertFalse(any(key[0] == 'season_episodes' for key in self.session.calls))

    def cross_midnight_during(self, operation):
        before = datetime(2026, 11, 30, 23, 59, 59, tzinfo=timezone.utc)
        midnight = datetime(2026, 12, 1, tzinfo=timezone.utc)

        def now(value):
            if value is not None:
                return value
            return midnight if any(key[0] == operation for key in self.session.calls) else before

        return patch.object(trakt_views, '_now', side_effect=now)

    def test_calendar_open_crossing_midnight_keeps_source_eligibility_and_season_counts_together(self):
        ref, item = self.source('calendar')
        calendar = self.session.responses[('calendar_shows', '2026-11-30', 7)]
        self.session.responses[('calendar_shows', '2026-12-01', 7)] = dict(calendar, start_date='2026-12-01')
        with self.cross_midnight_during('calendar_shows'):
            season, = self.reopen().widget_feed_seasons('calendar', ref, item)['items']
            self.assertEqual((season['upcoming'], season['aired_unwatched']), (1, 1))
            with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                self.reopen().widget_feed_seasons('calendar', ref, item)
        self.assertEqual([key[1] for key in self.session.calls if key[0] == 'calendar_shows'],
                         ['2026-11-30', '2026-12-01'])

    def test_continue_open_cannot_admit_a_pause_then_label_its_episode_upcoming(self):
        ref, item = self.source('continue')
        # The saved link predates a schedule correction. The air time arrives
        # during the account check, after this detail open started.
        self.episodes[0]['first_aired'] = '2026-12-01T00:00:00Z'
        with self.cross_midnight_during('settings'):
            with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                self.reopen().widget_feed_episode_details('continue', ref, item, 1, 1)
            self.assertNotIn(('show_seasons', 20), self.session.calls)
            row, = self.reopen().widget_feed_episode_details('continue', ref, item, 1, 1)['items']
            self.assertEqual(row['release_status'], 'aired')

    def test_continue_expiry_rechecks_source_before_season_counts_filters_and_details(self):
        ref, item = self.source('continue')
        original = deepcopy(self.session.responses)
        for change, method, args in (
                ('removed', 'widget_feed_seasons', ()),
                ('watched', 'widget_feed_episodes', (1, 'aired_unwatched')),
                ('reset', 'widget_feed_episode_details', (1, 2)),
                ('upcoming', 'widget_feed_episode_details', (1, 1))):
            with self.subTest(change=change):
                responses = self.session.responses = deepcopy(original)
                self.session.calls.clear()
                clock = [0]
                library = Library(self.session, preferences=self.preferences, cache=MemoryCache(clock=lambda: clock[0]))

                def expire(key):
                    if key != ('season_episodes', 20, 1):
                        return
                    clock[0] = 31
                    if change == 'removed':
                        responses[('paused',)] = []
                    elif change == 'watched':
                        progress = responses[('show_progress', 20, False)]['progress']
                        progress['seasons'][0]['episodes'][0]['completed'] = True
                    elif change == 'reset':
                        responses[('paused',)][0]['progress'] = 0
                    else:
                        responses[key]['episodes'][0]['first_aired'] = '2027-01-01T00:00:00Z'

                self.session.hook = expire
                with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                    getattr(library, method)('continue', ref, item, *args)
                self.assertEqual(self.session.calls.count(('paused',)), 2)
                self.assertEqual(self.session.calls.count(('show_progress', 20, False)), 2)

    def test_refreshed_continue_snapshot_has_the_same_checks_for_nested_and_direct_details(self):
        ref, item = self.source('continue')
        pause, = self.session.responses[('paused',)]
        reset = dict(pause, paused_at='2020-01-04T00:00:00Z', progress=0)
        moved = dict(reset, show={'ids': {'trakt': 30}})
        clock = [0]
        library = Library(self.session, preferences=self.preferences, cache=MemoryCache(clock=lambda: clock[0]))
        for error, refreshed in (
                ('mismatched_show', [pause, moved]),
                ('invalid_progress', [pause, dict(reset, paused_at=None)]),
                ('continue_limit_exceeded', [pause] * 101)):
            with self.subTest(error=error):
                self.session.responses[('paused',)] = [pause]
                self.session.calls.clear()

                def expire(key):
                    if key == ('season_episodes', 20, 1):
                        clock[0] += 31
                        self.session.responses[('paused',)] = refreshed

                self.session.hook = expire
                with self.assertRaisesRegex(ApiError, error):
                    library.widget_feed_episode_details('continue', ref, item, 1, 1)
                self.assertEqual(self.session.calls.count(('paused',)), 2)
                with self.assertRaisesRegex(ApiError, error):
                    self.reopen().widget_continue_details(ref, item)

        # A movie with the same numeric ID must not override the episode.
        movie = {'type': 'movie', 'movie': {'ids': {'trakt': 201}},
                 'progress': 90, 'paused_at': '2020-01-04T00:00:00Z'}
        self.session.hook = lambda key: None
        self.session.responses[('paused',)] = [pause, dict(reset, progress=45), movie]
        self.session.calls.clear()
        row, = library.widget_feed_episode_details('continue', ref, item, 1, 1)['items']
        self.assertEqual(row['progress'], 45)
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertNotIn(('watched_movies',), self.session.calls)

    def test_episode_only_continue_checks_new_pause_even_when_browsing_another_season(self):
        feed = 'continue_episodes'
        ref = next(row['ref'] for row in self.library.widget_continue_sources()['items'] if row.get('feed') == feed)
        item = self.library.widget_continue(ref, feed)['items'][0]['item_ref']
        responses = self.session.responses
        responses[('show_seasons', 20)]['seasons'].append({'number': 2, 'ids': {'trakt': 2002}, 'episode_count': 1})
        responses[('season_episodes', 20, 2)] = {'show_id': 20, 'episodes': [
            dict(self.episodes[0], season=2, ids={'trakt': 301})]}

        def update_pause(key):
            if key == ('season_episodes', 20, 2):
                responses[('paused',)][0]['progress'] = progress

        self.session.hook = update_pause
        progress = 45
        row, = self.reopen().widget_feed_episodes(feed, ref, item, 2)['items']
        self.assertEqual(row['trakt_id'], 301)
        progress = 100
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.reopen().widget_feed_episodes(feed, ref, item, 2)

    def test_calendar_reopen_rejects_replaced_or_moved_episode_before_history(self):
        ref, item = self.source('calendar')
        future = self.episodes[2]
        metadata = self.session.responses[('season_episodes', 20, 1)]
        for conflicting in (dict(future, ids={'trakt': 999}), dict(future, number=4)):
            metadata['episodes'] = self.episodes[:2] + [conflicting]
            for method, args in (('widget_feed_seasons', ()),
                                 ('widget_feed_episodes', (1, 'aired_unwatched')),
                                 ('widget_feed_episode_details', (1, 3))):
                with self.subTest(method=method, number=conflicting['number']):
                    self.session.calls.clear()
                    with self.assertRaisesRegex(ApiError, 'mismatched_show'):
                        getattr(self.reopen(), method)('calendar', ref, item, *args)
                    self.assertFalse(any(key[0] in {'show_progress', 'paused'} for key in self.session.calls))

        # A refreshed title with the same identity is valid.
        metadata['episodes'] = self.episodes[:2] + [dict(future, title='New title')]
        result = self.reopen().widget_feed_episode_details('calendar', ref, item, 1, 3)
        self.assertEqual(result['items'][0]['title'], 'New title')

    def test_continue_cannot_replace_source_identity_when_pause_snapshot_changes(self):
        ref, item = self.source('continue')
        metadata = self.session.responses[('season_episodes', 20, 1)]
        metadata['episodes'] = [dict(self.episodes[0], ids={'trakt': 999})] + self.episodes[1:]

        def remove_pause(key):
            if key == ('season_episodes', 20, 1):
                self.session.responses[('paused',)] = []

        self.session.hook = remove_pause
        with self.assertRaisesRegex(ApiError, 'mismatched_show'):
            self.reopen().widget_feed_episode_details('continue', ref, item, 1, 1)
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertEqual(self.session.calls.count(('show_progress', 20, False)), 1)

    def test_calendar_folder_rechecks_neighbors_and_other_shows_before_history(self):
        ref, item = self.source('calendar')
        entries = self.session.responses[('calendar_shows', '2026-11-30', 7)]['entries']
        future = dict(self.episodes[2], number=4, ids={'trakt': 204})
        entries.append(dict(entries[0], episode=future))
        self.session.responses[('show_seasons', 20)]['seasons'][0]['episode_count'] = 4
        self.episodes.append(future)
        detail = self.reopen().widget_feed_episode_details('calendar', ref, item, 1, 4)
        self.assertEqual(detail['items'][0]['trakt_id'], 204)

        for replacement in (dict(future, ids={'trakt': 999}), dict(future, number=5)):
            self.episodes[-1] = replacement
            self.session.calls.clear()
            with self.assertRaisesRegex(ApiError, 'mismatched_show'):
                self.reopen().widget_feed_episode_details('calendar', ref, item, 1, 4)
            self.assertFalse(any(key[0] in {'show_progress', 'paused'} for key in self.session.calls))

        # Another show's fourth episode may share the number but not the ID.
        entries[-1]['show'] = {'title': 'Another show', 'ids': {'trakt': 30}}
        self.episodes[-1] = future
        with self.assertRaisesRegex(ApiError, 'mismatched_show'):
            self.reopen().widget_feed_seasons('calendar', ref, item)
        self.episodes[-1] = dict(future, ids={'trakt': 999})
        detail = self.reopen().widget_feed_episode_details('calendar', ref, item, 1, 4)
        self.assertEqual(detail['items'][0]['trakt_id'], 999)
        self.episodes[-1] = dict(future, number=[])
        with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
            self.reopen().widget_feed_seasons('calendar', ref, item)

    def test_continue_folder_keeps_neighbor_identity_when_later_snapshot_drops_it(self):
        ref, item = self.source('continue')
        pauses = self.session.responses[('paused',)]
        neighbor = dict(self.episodes[1], ids={'trakt': 999})
        pauses.append(dict(pauses[0], episode=neighbor))

        def drop_neighbor(key):
            if key == ('season_episodes', 20, 1):
                pauses.pop()

        self.session.hook = drop_neighbor
        with self.assertRaisesRegex(ApiError, 'mismatched_show'):
            self.reopen().widget_feed_episode_details('continue', ref, item, 1, 2)
        self.assertEqual(self.session.calls.count(('paused',)), 1)
        self.assertEqual(self.session.calls.count(('show_progress', 20, False)), 1)
        self.assertNotIn(('episode_details', 20, 1, 2), self.session.calls)

    def test_calendar_can_browse_earlier_episodes_before_future_metadata_arrives(self):
        ref, item = self.source('calendar')
        self.session.responses[('season_episodes', 20, 1)]['episodes'] = self.episodes[:2]
        self.session.responses[('show_seasons', 20)]['seasons'][0]['episode_count'] = 2
        rows = self.reopen().widget_feed_episodes('calendar', ref, item, 1)['items']
        self.assertEqual([row['episode'] for row in rows], [1, 2])

    def test_missing_season_and_count_mismatch_stop_nested_history_reads(self):
        ref, item = self.source('calendar')
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_feed_episodes('calendar', ref, item, 2)
        self.assertFalse(any(key[0] in {'show_progress', 'paused', 'season_episodes'} for key in self.session.calls))
        self.session.responses[('show_seasons', 20)]['seasons'][0]['episode_count'] = 2
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'incomplete_series'):
            self.reopen().widget_feed_episodes('calendar', ref, item, 1)
        self.assertFalse(any(key[0] in {'show_progress', 'paused'} for key in self.session.calls))

    def test_nested_mutation_stops_reads_and_clears_private_cache(self):
        for feed in FEEDS:
            for mutation in ('account', 'epoch', 'revision'):
                with self.subTest(feed=feed, mutation=mutation):
                    self.setUp()
                    ref, item = self.source(feed)
                    def changed(key):
                        if key[0] == 'season_episodes':
                            if mutation == 'account':
                                self.session.generation += 1
                            elif mutation == 'epoch':
                                self.preferences.clear_all()
                            else:
                                self.session.data_revision += 1
                    self.session.hook = changed
                    with self.assertRaises((AuthError, ApiError)):
                        self.library.widget_feed_seasons(feed, ref, item)
                    nested = next(i for i, key in enumerate(self.session.calls) if key[0] == 'season_episodes')
                    self.assertFalse(any(key[0] in {'show_progress', 'paused'} for key in self.session.calls[nested + 1:]))
                    self.assertIsNone(self.library._generation)

    def test_next_directory_rechecks_account_after_binding_the_show_to_all_rows(self):
        for directory, args in [('widget_feed_seasons', ()), ('widget_feed_episodes', (1,))]:
            with self.subTest(directory=directory):
                ref, item = self.source('next')

                def switch_during_projection(rows, show):
                    bound = Library._with_show_identity(rows, show)
                    # Skip the initial one-episode Next match. Switch when the
                    # full season summary or episode directory has been built.
                    if 'total' in bound[0] or len(bound) == len(self.episodes):
                        self.session.generation += 1
                    return bound

                with patch.object(self.library, '_with_show_identity', side_effect=switch_during_projection):
                    with self.assertRaisesRegex(AuthError, 'session_changed'):
                        getattr(self.library, directory)('next', ref, item, *args)
                self.assertIsNone(self.library._generation)

    def test_next_selection_mutation_and_final_guard_reject_stale_rows(self):
        ref, item = self.source('next')
        def changed(key):
            if key[0] == 'season_episodes':
                self.preferences.save('synthetic-a', [])
        self.session.hook = changed
        with self.assertRaises((AuthError, ApiError)):
            self.library.widget_feed_episodes('next', ref, item, 1)
        self.session.hook = lambda key: None
        self.preferences.save('synthetic-a', ['trakt-list:1'])
        for feed in FEEDS:
            self.library = self.reopen()
            ref, item = self.source(feed)
            result = self.library.widget_feed_episodes(feed, ref, item, 1)
            self.session.data_revision += 1
            with self.assertRaisesRegex(ApiError, 'data_changed'):
                result['guard']()

    def test_reopen_preserves_scope_but_missing_episode_fails(self):
        ref, item = self.source('calendar')
        before = self.library.widget_feed_episode_details('calendar', ref, item, 1, 1)['items']
        self.assertEqual(self.reopen().widget_feed_episode_details('calendar', ref, item, 1, 1)['items'], before)
        self.session.responses[('season_episodes', 20, 1)]['episodes'] = self.episodes[1:]
        self.session.responses[('show_seasons', 20)]['seasons'][0]['episode_count'] = 2
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.reopen().widget_feed_episode_details('calendar', ref, item, 1, 1)


if __name__ == '__main__':
    unittest.main()
