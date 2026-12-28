"""Combined movie views against synthetic snapshots and temporary preferences."""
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


def movie(ident, released='2020-01-01'):
    return {'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': f'Movie {ident}',
                                      'released': released}}


class Session:
    def __init__(self):
        self.generation, self.data_revision = 1, 0
        self.account = 'synthetic'
        self.calls = []
        self.hook = lambda operation: None
        self.sources = {1: [movie(1), movie(2), movie(3, '2030-01-01')],
                        2: [dict(movie(2), rank=3), movie(4, None), movie(5, '2021-01-01')]}
        self.pauses = [{'type': 'movie', 'movie': {'ids': {'trakt': 2}},
                        'progress': 42, 'paused_at': '2022-01-01T00:00:00Z'}]
        self.watched = (1,)

    def cache_key(self):
        return self.generation

    def assert_current(self, generation):
        if generation != self.generation:
            raise AuthError('session_changed')

    def read(self, operation, *args):
        self.calls.append(operation)
        self.hook(operation)
        if operation == 'settings':
            return {'user': {'ids': {'uuid': self.account}}}
        if operation == 'lists':
            return [ListRef(i, 'me', f'List {i}', True) for i in self.sources]
        if operation == 'list_items':
            return self.sources[args[1]]
        return {'paused': self.pauses, 'watched_movies': self.watched}[operation]


class CombinedMoviesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.preferences = AccountPreferences(temp.name)
        self.session = Session()
        self.choose(1, 2)
        self.library = self.reopen()
        self.ref = self.library.widget_combined_sources()['items'][0]['ref']
        clock = patch.object(trakt_views, '_now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
        clock.start()
        self.addCleanup(clock.stop)

    def reopen(self):
        return Library(self.session, preferences=self.preferences, cache=MemoryCache(ttl=0))

    def choose(self, *keys):
        self.preferences.save(self.session.account, [f'trakt-list:{i}' for i in keys])

    def view(self, mode='all'):
        return self.library.widget_combined_movies(self.ref, mode)

    def test_opaque_account_source_and_movie_only_domain(self):
        self.assertEqual(self.session.calls, ['settings'])
        self.assertRegex(self.ref, r'^[a-f0-9]{64}$')
        self.assertEqual(self.reopen().widget_combined_sources()['items'][0]['ref'], self.ref)
        epoch, other = self.preferences.widget_feed_snapshot('synthetic', 'continue')
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_combined_movies(other, 'all')
        with self.assertRaises(PreferencesError):
            self.preferences.widget_feed_item_refs('synthetic', 'combined_movies', [('episode', 2)], epoch)
        other_item = self.preferences.widget_feed_item_refs('synthetic', 'continue', [('movie', 2)], epoch)[0]
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_combined_details(self.ref, 'all', other_item)
        self.session.account = 'another'
        self.session.generation += 1
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.view()

    def test_filters_join_one_snapshot_across_overlapping_sources(self):
        for mode, ids in [('all', [2, 5, 3, 4, 1]), ('unwatched', [2, 5, 3, 4]),
                          ('released_unwatched', [2, 5]), ('unfinished', [2]), ('upcoming', [3]),
                          ('watched', [1]), ('released_no_pause', [5]), ('undated_unwatched', [4])]:
            with self.subTest(mode=mode):
                self.session.calls.clear()
                rows = self.view(mode)['items']
                self.assertEqual([row['trakt_id'] for row in rows], ids)
                self.assertTrue(all(not row['playable'] for row in rows))
                self.assertEqual(self.session.calls, ['lists', 'list_items', 'list_items',
                                                       'paused', 'watched_movies'])

    def test_merged_progress_reuses_validated_descriptions_and_dates(self):
        for entry in (self.session.sources[1][1], self.session.sources[2][0]):
            media = entry['movie']
            media['ids']['tmdb'] = 500
            media.update(overview='A synthetic movie.', rating=8.25, votes=10, year=2020)
        self.session.pauses.append(dict(self.session.pauses[0], movie={'ids': {'trakt': 1}}))
        with patch.object(trakt_views, '_validate_title', wraps=trakt_views._validate_title) as validate, \
                patch.object(trakt_views, 'metadata_rows', wraps=trakt_views.metadata_rows) as normalize:
            rows = self.view()['items']
        # Each of the six list entries is validated, including the repeated movie.
        self.assertEqual(validate.call_count, 6)
        normalize.assert_not_called()
        self.assertEqual([r['trakt_id'] for r in rows], [2, 5, 3, 4, 1])
        paused, undated, watched = rows[0], rows[-2], rows[-1]
        self.assertEqual((paused['tmdb_id'], paused['year'], paused['overview'],
                          paused['trakt_rating'], paused['trakt_votes'], paused['progress']),
                         (500, 2020, 'A synthetic movie.', 8.25, 10, 42))
        self.assertEqual((undated['release_status'], undated['release_at']), ('unknown_date', None))
        self.assertEqual((watched['progress'], watched['last_played']), (0, None))
        self.assertTrue(all(r['pause_checked'] for r in rows))

    def test_conflicting_optional_fields_are_rejected_before_history(self):
        self.session.sources[2][0]['movie']['overview'] = 'Different description'
        with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
            self.view()
        self.assertNotIn('paused', self.session.calls)

    def test_no_pause_requires_complete_evidence_in_both_scopes(self):
        list_ref = self.library.widget_sources()['items'][0]['ref']
        for pauses in (None, (), [{}], [{'type': 'movie'}], [{'type': 'unknown'}]):
            self.session.pauses = pauses
            with self.assertRaisesRegex(ApiError, 'invalid_progress'):
                self.view('released_no_pause')
            with self.assertRaisesRegex(ApiError, 'invalid_progress'):
                self.library.widget_list(list_ref, movie_filter='released_no_pause')
        self.session.pauses = []
        self.assertEqual([r['trakt_id'] for r in self.view('released_no_pause')['items']], [5, 2])
        self.assertEqual([r['trakt_id'] for r in self.library.widget_list(
            list_ref, movie_filter='released_no_pause')['items']], [2])

    def test_direct_list_uses_the_same_join_time_for_movie_filter_and_display(self):
        self.session.sources[1] = [movie(2, '2026-01-01')]
        before = datetime(2025, 12, 31, 23, 59, tzinfo=timezone.utc)
        after = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def clock(value):
            if value is not None:
                return value
            return after if 'watched_movies' in self.session.calls else before

        with patch.object(trakt_views, '_now', clock):
            row, = self.library.movie_view('trakt-list:1', movie_filter='unfinished')
        self.assertEqual((row['trakt_id'], row['release_status'], row['progress']), (2, 'aired', 42))

    def test_stale_single_list_stops_before_further_history_reads(self):
        ref = self.library.widget_sources()['items'][0]['ref']
        for stage in ('list_items', 'paused'):
            self.choose(1, 2)
            self.session.hook = lambda operation: self.choose(2) if operation == stage else None
            with self.assertRaises(PreferencesError):
                self.library.widget_list_page(ref, 1, movie_filter='released_no_pause')
            self.assertEqual(self.session.calls[-1], stage)

    def test_invalid_arguments_do_not_read_lists(self):
        for mode in (None, True, 'never_started', []):
            with self.assertRaisesRegex(ApiError, 'invalid_filter'):
                self.view(mode)
        for page in (0, 501, True, None):
            with self.assertRaisesRegex(ApiError, 'invalid_page'):
                self.library.widget_combined_page(self.ref, 'all', page)
        self.assertEqual(self.session.calls, ['settings'])

    def test_mixed_sources_validate_all_entries_without_unneeded_history(self):
        self.choose()
        self.assertEqual(self.view()['items'], [])
        self.choose(1)
        self.session.sources[1] = [{'type': 'show', 'show': {'ids': {'trakt': 1}, 'title': 'Show'}},
                                   {'type': 'person', 'person': {'ids': {'trakt': 1}}}]
        with patch.object(trakt_views, '_list_description', wraps=trakt_views._list_description) as project:
            result = self.view()
            project.assert_not_called()
        self.assertEqual(result['items'], [])
        self.assertEqual(result['unsupported_count'], 1)
        self.choose(1, 2)
        self.session.sources[1][0]['show']['title'] = ''
        with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
            self.view()
        self.assertNotIn('paused', self.session.calls)
        self.assertNotIn('watched_movies', self.session.calls)

    def test_conflict_on_later_source_rejects_entire_page(self):
        self.session.sources[1] = [movie(i) for i in range(1, 22)]
        self.session.sources[2] = [movie(21, '2021-01-01')]
        with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
            self.library.widget_combined_page(self.ref, 'all', 1)
        self.assertNotIn('paused', self.session.calls)

    def test_exact_bounds_then_overflow_before_history(self):
        self.session.sources.update({3: [], 4: [], 5: [], 6: []})
        self.choose(1, 2, 3, 4, 5)
        self.session.sources[1] = [movie(i) for i in range(1, 10001)]
        self.session.sources[2] = [movie(1)]
        self.assertEqual(len(self.view()['items']), 10000)
        self.session.calls.clear()
        self.session.sources[2].append(movie(10001))
        with self.assertRaisesRegex(ApiError, 'combined_movies_limit'):
            self.view('unfinished')
        self.assertNotIn('paused', self.session.calls)
        self.choose(1, 2, 3, 4, 5, 6)
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'combined_movies_limit'):
            self.view()
        self.assertNotIn('list_items', self.session.calls)

    def test_issue_only_visible_refs_and_saved_detail_rechecks_filtered_identity(self):
        self.session.sources[1] = [movie(i) for i in range(1, 22)]
        self.session.sources[2] = []
        with patch.object(self.preferences, 'widget_feed_item_refs',
                          wraps=self.preferences.widget_feed_item_refs) as refs:
            page = self.library.widget_combined_page(self.ref, 'all', 2)
            self.assertEqual(page['total_items'], 21)
            self.assertEqual(refs.call_args.args[2], [('movie', 1)])
        saved = page['items'][0]['item_ref']
        self.session.watched = ()
        self.library = self.reopen()
        result = self.library.widget_combined_details(self.ref, 'unwatched', saved)
        self.assertEqual(result['items'][0]['trakt_id'], 1)
        self.session.watched = (1,)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_combined_details(self.ref, 'unwatched', saved)
        self.choose(2)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_combined_details(self.ref, 'all', saved)

    def test_combined_pages_and_detail_preserve_single_list_progress_across_filters(self):
        # Same-day releases and tied pauses exercise the text identity tiebreaker.
        titles = [movie(i, (None, '2024-01-01', '2024-01-01', '2030-01-01')[i % 4])
                  for i in range(81, 0, -1)]
        self.session.sources = {1: titles, 2: deepcopy(titles[::3])}
        self.session.watched = tuple(range(1, 82, 5))
        self.session.pauses = [{'type': 'movie', 'movie': {'ids': {'trakt': i}}, 'progress': 40,
                                'paused_at': f'2025-01-01T00:00:00.00000{i % 3}Z'}
                               for i in range(1, 82, 2)]
        ref = self.library.widget_sources()['items'][0]['ref']
        for mode in sorted(trakt_views.MOVIE_FILTERS):
            with self.subTest(mode=mode):
                expected = self.library.widget_list(ref, movie_filter=mode)['items']
                rows = []
                for page in range(1, (len(expected) + 19) // 20 + 1):
                    result = self.library.widget_combined_page(self.ref, mode, page)
                    self.assertEqual(result['total_items'], len(expected))
                    rows.extend(result['items'])
                self.assertEqual([dict(row, item_ref=None) for row in rows],
                                 [dict(row, item_ref=None) for row in expected])
                saved = rows[-1]
                detail = self.library.widget_combined_details(self.ref, mode, saved['item_ref'])
                self.assertEqual(detail['items'], [saved])

    def test_combined_movie_display_waits_for_filter_page_and_unique_detail_membership(self):
        self.session.sources = {1: [movie(i) for i in range(1, 102)], 2: [movie(2)]}
        displayed = []
        display = trakt_views._ListTitle.display

        def project(record):
            displayed.append(record.trakt_id)
            return display(record)

        with patch.object(trakt_views._ListTitle, 'display', project):
            self.view('unfinished')
            self.assertEqual(displayed, [2])
            displayed.clear()
            page = self.library.widget_combined_page(self.ref, 'all', 6)
            saved, = page['items']
            self.assertEqual(displayed, [saved['trakt_id']])
            displayed.clear()
            self.library.widget_combined_details(self.ref, 'all', saved['item_ref'])
            self.assertEqual(displayed, [saved['trakt_id']])
            self.session.pauses.append({'type': 'movie', 'movie': {'ids': {'trakt': 101}},
                                        'progress': 50, 'paused_at': 'bad date'})
            with self.assertRaisesRegex(ApiError, 'invalid_progress'):
                self.library.widget_combined_page(self.ref, 'watched', 1)
            self.assertEqual(displayed, [saved['trakt_id']])

    def test_detail_skips_sorting_but_checks_every_eligible_movie_and_rejects_ambiguity(self):
        saved = self.view('unwatched')['items'][0]['item_ref']
        self.session.calls.clear()
        with patch.object(trakt_views, 'widget_order', wraps=trakt_views.widget_order) as order:
            result = self.library.widget_combined_details(self.ref, 'unwatched', saved)
            order.assert_not_called()
        self.assertEqual([row['trakt_id'] for row in result['items']], [2])
        self.assertEqual(self.session.calls, ['lists', 'list_items', 'list_items', 'paused', 'watched_movies'])
        with patch.object(self.preferences, 'widget_feed_item_refs', return_value=[saved] * 4) as refs:
            with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                self.library.widget_combined_details(self.ref, 'unwatched', saved)
            self.assertCountEqual(refs.call_args.args[2], [('movie', ident) for ident in (2, 3, 4, 5)])

    def test_progress_and_item_refs_stay_private_to_each_projection(self):
        original = deepcopy(self.session.sources)
        library = Library(self.session, preferences=self.preferences, cache=MemoryCache(clock=lambda: 0))
        first = library.widget_combined_page(self.ref, 'all', 1)['items'][0]
        saved = first['item_ref']
        first.update(title='Edited', progress=0, watched=True, item_ref='changed')
        self.session.calls.clear()
        detail, = library.widget_combined_details(self.ref, 'unfinished', saved)['items']
        self.assertEqual((detail['title'], detail['progress'], detail['watched'], detail['item_ref']),
                         ('Movie 2', 42, False, saved))
        self.assertEqual(self.session.calls, [])
        self.assertEqual(self.session.sources, original)

    def test_partial_reads_and_invalid_progress_never_infer_unwatched(self):
        for step in ('list_items', 'paused', 'watched_movies'):
            def fail(operation):
                if operation == step:
                    raise ApiError('invalid_pagination')
            self.session.hook = fail
            with self.assertRaisesRegex(ApiError, 'invalid_pagination'):
                self.view('unwatched')
        self.session.hook = lambda operation: None
        for malformed in (None, (1, True), (1, 1), ({},)):
            self.session.watched = malformed
            with self.assertRaisesRegex(ApiError, 'invalid_progress'):
                self.view('unwatched')
        self.session.watched = ()
        self.session.pauses[0]['progress'] = 101
        with self.assertRaisesRegex(ApiError, 'invalid_progress'):
            self.view()

    def test_guard_matches_existing_refs_and_rechecks_them_in_one_transaction(self):
        epoch, selected, refs = self.preferences.widget_snapshot(self.session.account)
        self.assertEqual(self.preferences.widget_selection_snapshot(self.session.account, 'combined_movies'),
                         (epoch, selected, refs, self.ref))
        guard = self.view()['guard']
        with patch.object(self.preferences, '_transaction', wraps=self.preferences._transaction) as transactions:
            guard()
            self.assertEqual(transactions.call_count, 1)
        self.preferences.clear(self.session.account)
        self.choose(1, 2)
        with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
            guard()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.reopen().widget_combined_movies(self.ref, 'all')

    def test_guard_rejects_revision_change_during_preference_read(self):
        guard = self.view()['guard']
        snapshot = self.preferences.widget_selection_snapshot

        def revise(*args):
            result = snapshot(*args)
            self.session.data_revision += 1
            return result

        with patch.object(self.preferences, 'widget_selection_snapshot', revise):
            with self.assertRaisesRegex(ApiError, 'data_changed'):
                guard()
        self.assertIsNone(self.library._generation)

    def test_guard_stops_changed_reads_and_staged_render(self):
        for step in ('lists', 'list_items', 'paused', 'watched_movies'):
            self.choose(1, 2)
            self.session.hook = lambda op: self.choose(2) if op == step else None
            with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
                self.view()
            self.assertEqual(self.session.calls[-1], step)
        self.session.hook = lambda op: None
        result = self.view()
        self.choose(1)
        with self.assertRaises(PreferencesError):
            result['guard']()
        result = self.view()
        self.session.generation += 1
        with self.assertRaises(AuthError):
            result['guard']()
