"""Selected title catalogue with an offline session and temporary preferences."""
from datetime import datetime, timezone
import gc
from itertools import combinations
import tempfile
import unittest
from unittest.mock import patch
from weakref import ref

from test_combined_movies import Session
from resources.lib import trakt_views
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_library import Library, MemoryCache
from resources.lib.trakt_preferences import AccountPreferences, PreferencesError


def title(ident, name='Series', kind='movie', year=2020):
    return {'type': kind, kind: {'ids': {'trakt': ident}, 'title': name, 'year': year}}


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = AccountPreferences(tmp.name)
        self.session = Session()
        self.session.sources = {
            1: [title(1), title(1, kind='show'), title(2, 'Straße ?*', 'show', None)],
            2: [dict(title(1), rank=2), title(3, 'SERIES', year=2010), title(4, 'series', year=None),
                {'type': 'episode', 'episode': {'ids': {'trakt': 1}}}]}
        self.choose(1, 2)
        self.library = self.reopen()
        self.sources = self.library.widget_catalogue_sources()
        self.refs = {row['feed']: row['ref'] for row in self.sources['items']}

    def choose(self, *ids):
        self.store.save(self.session.account, [f'trakt-list:{i}' for i in ids])

    def reopen(self):
        return Library(self.session, preferences=self.store, cache=MemoryCache(ttl=0))

    def view(self, feed='catalogue_all'):
        return self.library.widget_catalogue(feed, self.refs[feed])

    def test_sources_and_mixed_identity_order_without_history_or_discovery_reads(self):
        self.assertEqual(self.session.calls, ['settings'])
        self.assertEqual(list(self.refs), ['catalogue_all', 'catalogue_movies', 'catalogue_shows',
                                           'catalogue_shared', 'catalogue_released', 'catalogue_upcoming',
                                           'catalogue_next_30', 'catalogue_undated', 'catalogue_single',
                                           'catalogue_released_movies', 'catalogue_released_shows',
                                           'catalogue_upcoming_movies', 'catalogue_upcoming_shows'])
        self.assertEqual(len(set(self.refs.values())), 13)
        result = self.view()
        self.assertEqual(self.session.calls, ['settings', 'lists', 'list_items', 'list_items'])
        self.assertEqual(result['unsupported_count'], 1)
        rows = result['items']
        self.assertEqual([(r['kind'], r['trakt_id'], r['list_count']) for r in rows],
                         [('movie', 3, 1), ('movie', 1, 2), ('show', 1, 1), ('movie', 4, 1), ('show', 2, 1)])
        self.assertTrue(all(row['watched'] is None and not row['playable'] for row in rows))
        for key in ('source_item', 'item_ref'):
            self.assertEqual(len({r[key] for r in rows}), 5)
        for feed, expected in [('movies', [3, 1, 4]), ('shows', [1, 2]), ('shared', [1])]:
            self.assertEqual([r['trakt_id'] for r in self.view('catalogue_' + feed)['items']], expected)
        self.assertEqual(set(self.session.calls), {'settings', 'lists', 'list_items'})

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_utc_window_includes_now_only_in_released_and_day_thirty_in_window(self, clock):
        def dated(i, name, value, kind='movie'):
            entry = title(i, name, kind)
            entry[kind]['released' if kind == 'movie' else 'first_aired'] = value
            return entry
        self.session.sources = {1: [
            dated(1, 'Z', '2026-01-01'), dated(2, 'a', '2026-01-01T02:00:00+02:00', 'show'),
            dated(3, 'old', '2025-12-30'), dated(4, 'first', '2026-01-01T00:00:01Z', 'show'),
            dated(5, 'last', '2026-01-31'), dated(6, 'later', '2026-01-31T00:00:00.001Z', 'show'),
            dated(7, 'bad', '2026-02-30'), dated(8, 'absent', None, 'show'),
            dated(9, 'naive', '2026-01-20T10:00:00', 'show')], 2: [dated(5, 'last', '2026-01-31')]}
        for feed, ids in [('released', [2, 1, 3]), ('upcoming', [4, 5, 6]),
                          ('next_30', [4, 5]), ('undated', [8, 7, 9]),
                          ('released_movies', [1, 3]), ('released_shows', [2]),
                          ('upcoming_movies', [5]), ('upcoming_shows', [4, 6])]:
            with self.subTest(feed=feed):
                rows = self.view('catalogue_' + feed)['items']
                self.assertEqual([row['trakt_id'] for row in rows], ids)
        row = self.view('catalogue_next_30')['items'][1]
        self.assertEqual(row['list_count'], 2)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_details('catalogue_upcoming', self.refs['catalogue_upcoming'],
                                                  row['item_ref'])
        clock.return_value = datetime(2026, 1, 31, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_details('catalogue_next_30', self.refs['catalogue_next_30'],
                                                  row['item_ref'])
        self.assertEqual(self.view('catalogue_released')['items'][0]['trakt_id'], 5)
        self.assertEqual(set(self.session.calls), {'settings', 'lists', 'list_items'})

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_typed_dates_keep_overlapping_ids_and_membership_scoped_to_current_view(self, clock):
        film, series = title(1), title(1, kind='show')
        film['movie']['released'] = '2026-01-02'
        series['show']['first_aired'] = '2026-01-02T03:00:00+02:00'
        self.session.sources = {1: [film, series], 2: [series]}
        scopes = {}
        for media, expected, other in [('movies', [1], 'show'), ('shows', [1, 2], 'movie')]:
            feed = 'catalogue_upcoming_' + media
            ref = self.refs[feed]
            row, = self.view(feed)['items']
            scope = (feed, ref, row['item_ref'])
            scopes[media] = scope
            folders = self.reopen().widget_catalogue_lists(*scope)['items']
            self.assertEqual([folder['position'] for folder in folders], expected)
            epoch, _ = self.store.widget_feed_snapshot(self.session.account, feed)
            with self.assertRaisesRegex(PreferencesError, 'invalid_widget_reference'):
                self.store.widget_feed_item_refs(self.session.account, feed, [(other, 1)], epoch)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_details(*scopes['shows'][:2], scopes['movies'][2])
        clock.return_value = datetime(2026, 1, 2, tzinfo=timezone.utc)
        for action in (self.library.widget_catalogue_details, self.library.widget_catalogue_lists):
            with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                action(*scopes['movies'])
            self.assertTrue(action(*scopes['shows'])['items'])
        self.assertEqual(self.view('catalogue_released_shows')['items'], [])
        self.assertEqual(self.view('catalogue_released_movies')['items'][0]['kind'], 'movie')
        self.assertEqual(set(self.session.calls), {'settings', 'lists', 'list_items'})

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_chronological_order_precedes_paging_and_still_validates_hidden_titles(self, clock):
        self.session.sources = {1: [], 2: [title(99)]}
        for day in range(1, 24):
            item = title(day, f'Movie {day:02d}')
            item['movie']['released'] = f'2025-12-{day:02d}'
            self.session.sources[1].append(item)
        for feed in ('catalogue_released', 'catalogue_released_movies'):
            page = self.library.widget_catalogue_page(feed, self.refs[feed], 2)
            self.assertEqual(page['total_items'], 23)
            self.assertEqual([r['trakt_id'] for r in page['items']], [3, 2, 1])
        self.session.sources[2].append(title(1))
        with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
            self.library.widget_catalogue_page(feed, self.refs[feed], 1)

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_only_visible_date_rows_need_title_order_and_lookup_needs_none(self, clock):
        ordered = []

        class TrackedTitle(str):
            def casefold(self):
                ordered.append(str(self))
                return super().casefold()

        def movie(ident, name, date):
            entry = title(ident, TrackedTitle(name))
            entry['movie']['released'] = date
            return entry

        shared = movie(2, 'Alpha', '2026-01-02')
        self.session.sources = {1: [movie(1, 'Zulu', '2026-01-02'), shared],
                                2: [shared, movie(3, 'Hidden', '2026-02-01')]}
        feed = 'catalogue_next_30'
        rows = self.view(feed)['items']
        self.assertEqual([row['trakt_id'] for row in rows], [2, 1])
        self.assertNotIn('Hidden', ordered)
        ordered.clear()
        scope = feed, self.refs[feed], rows[0]['item_ref']
        self.assertEqual(self.library.widget_catalogue_details(*scope)['items'], rows[:1])
        lists = self.library.widget_catalogue_lists(*scope)['items']
        self.assertEqual([row['position'] for row in lists], [1, 2])
        self.assertEqual(ordered, [])

    def test_local_query_is_trimmed_casefolded_literal_and_not_retained_in_results(self):
        for invalid in ('', '   ', 'bad\ninput', 'x' * 129, None, True):
            with self.assertRaisesRegex(ApiError, 'invalid_search'):
                self.library.search_catalogue(invalid)
        self.assertEqual(self.session.calls, ['settings'])
        with patch.object(self.store, 'widget_feed_item_refs') as issue, \
             patch.object(self.store, 'widget_item_refs') as bind:
            result = self.library.search_catalogue('  STRASSE ?*  ')
            issue.assert_not_called()
            bind.assert_not_called()
        self.assertTrue({'item_ref', 'source_ref', 'source_item'}.isdisjoint(result['items'][0]))
        self.assertEqual([r['title'] for r in result['items']], ['Straße ?*'])
        self.assertNotIn('STRASSE', repr(result))
        self.assertEqual(self.library.search_catalogue('.*')['items'], [])
        self.assertEqual(len(self.library.search_catalogue('eries')['items']), 4)
        self.assertEqual(set(self.session.calls), {'settings', 'lists', 'list_items'})
        self.choose(2)
        with self.assertRaises(PreferencesError):
            result['guard']()

    def test_search_membership_keeps_saved_positions_and_rejects_stale_views(self):
        self.choose(2, 1)
        membership = self.library.search_catalogue('series')['membership']
        self.session.calls.clear()
        # Same Trakt ID, movie shared and show only in the second selected list.
        self.assertEqual(membership(1), ((1, True, 'List 2'), (2, True, 'List 1')))
        self.assertEqual(membership(2), ((2, True, 'List 1'),))
        for bad in (True, -1, 4):
            with self.assertRaises(ApiError):
                membership(bad)
        self.assertEqual(self.session.calls, [])
        self.choose(1, 2)
        with self.assertRaises(PreferencesError):
            membership(1)
        fresh = self.library.search_catalogue('series')['membership']
        self.session.generation += 1
        with self.assertRaises(AuthError):
            fresh(1)

    def test_local_search_links_only_the_chosen_identity_under_the_original_guard(self):
        result = self.library.search_catalogue('series')
        folder = result['folder']
        self.session.calls.clear()
        with self.assertRaises(ApiError):
            folder(1, seasons=True)
        for bad in (False, -1, 4):
            with self.assertRaises(ApiError):
                folder(bad)
        route, fields = folder(2, seasons=True)
        self.assertEqual(route, 'trakt_seasons')
        self.assertEqual(self.session.calls, [])
        self.assertEqual(self.library.widget_details(fields['ref'], fields['item'])['items'][0]['kind'], 'show')
        self.choose(2)
        with self.assertRaises(PreferencesError):
            folder(2)

    def test_restart_rebinds_first_list_but_old_actions_require_the_original_list(self):
        shared = self.view('catalogue_shared')['items'][0]
        args = ('catalogue_shared', self.refs['catalogue_shared'], shared['item_ref'])
        original = self.library.widget_details(shared['source_ref'], shared['source_item'])
        self.assertEqual(original['items'][0]['kind'], 'movie')
        self.choose(2, 1)
        self.library = self.reopen()
        moved = self.library.widget_catalogue_details(*args)['items'][0]
        self.assertNotEqual(moved['source_ref'], shared['source_ref'])
        self.assertNotEqual(moved['source_item'], shared['source_item'])
        self.assertEqual(moved['item_ref'], shared['item_ref'])
        self.assertEqual(moved['list_count'], 2)
        self.session.sources[1].pop(0)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_details(*args)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_details(shared['source_ref'], shared['source_item'])

    def test_containing_lists_are_scoped_by_kind_feed_account_and_current_selection(self):
        single = self.view('catalogue_single')['items']
        self.assertEqual([(r['kind'], r['trakt_id']) for r in single],
                         [('movie', 3), ('show', 1), ('movie', 4), ('show', 2)])
        scope = ('catalogue_single', self.refs['catalogue_single'], single[1]['item_ref'])
        self.session.calls.clear()
        lists = self.library.widget_catalogue_lists(*scope)
        self.assertEqual(self.session.calls, ['lists', 'list_items', 'list_items'])
        self.assertEqual(lists['items'], [{'name': 'List 1', 'personal': True,
                                           'ref': single[1]['source_ref'], 'position': 1}])
        self.choose(2, 1)
        with self.assertRaises(PreferencesError):
            lists['guard']()
        self.assertEqual(self.reopen().widget_catalogue_lists(*scope)['items'][0]['position'], 2)
        self.session.sources[2].append(title(1, kind='show'))
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_lists(*scope)
        self.session.account = 'other'
        self.session.generation += 1
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_lists(*scope)

    def test_all_five_list_memberships_keep_saved_order_counts_and_first_source(self):
        order = (4, 1, 5, 3, 2)
        groups = [group for size in range(1, 6) for group in combinations(order, size)]
        expected = dict(enumerate(groups, start=1))
        self.session.sources = {key: [title(ident) for ident, group in expected.items() if key in group]
                                for key in order}
        self.choose(*order)
        self.library = self.reopen()
        rows = self.view()['items']
        self.assertEqual(len(rows), 31)
        self.assertEqual(len(self.view('catalogue_shared')['items']), 26)
        self.assertEqual(len(self.view('catalogue_single')['items']), 5)
        for row in rows:
            group = expected[row['trakt_id']]
            self.assertEqual(row['list_count'], len(group))
            self.session.calls.clear()
            folders = self.library.widget_catalogue_lists(
                'catalogue_all', self.refs['catalogue_all'], row['item_ref'])['items']
            self.assertEqual(self.session.calls, ['lists'] + ['list_items'] * 5)
            self.assertEqual(row['source_ref'], folders[0]['ref'])
            self.assertEqual([(item['name'], item['position']) for item in folders],
                             [(f'List {key}', order.index(key) + 1) for key in group])

    def test_late_source_error_does_not_show_partial_memberships(self):
        row = self.view('catalogue_shared')['items'][0]
        self.session.calls.clear()
        def fail(operation):
            if operation == 'list_items' and self.session.calls.count(operation) == 2:
                raise ApiError('transport')
        self.session.hook = fail
        with self.assertRaisesRegex(ApiError, 'transport'):
            self.library.widget_catalogue_lists('catalogue_shared', self.refs['catalogue_shared'], row['item_ref'])

    def test_uncached_raw_lists_are_released_before_next_read_and_page_binding(self):
        class Payload(list):
            pass

        payloads = []
        read = self.session.read
        issue = self.store.widget_feed_item_refs

        def check_released():
            gc.collect()
            self.assertTrue(all(previous() is None for previous in payloads))

        def fetch(operation, *args):
            if operation != 'list_items':
                return read(operation, *args)
            check_released()
            entries = Payload(read(operation, *args))
            payloads.append(ref(entries))
            return entries

        def bind(*args, **kwargs):
            check_released()
            return issue(*args, **kwargs)

        self.session.read = fetch
        with patch.object(self.store, 'widget_feed_item_refs', bind):
            page = self.library.widget_catalogue_page('catalogue_all', self.refs['catalogue_all'], 1)
        self.assertEqual(len(payloads), 2)
        self.assertEqual([row['list_count'] for row in page['items']], [1, 2, 1, 1, 1])

    def test_display_only_the_requested_page_search_match_or_details(self):
        self.session.sources = {1: [title(i) for i in range(1, 101)], 2: [title(101, 'Unique')]}
        feed = 'catalogue_all'
        displayed = []
        display = trakt_views._ListTitle.display

        def project(record):
            displayed.append(record.trakt_id)
            return display(record)

        with patch.object(trakt_views._ListTitle, 'display', project):
            page = self.library.widget_catalogue_page(feed, self.refs[feed], 6)
            self.assertEqual(displayed, [101])
            row, = page['items']
            scope = feed, self.refs[feed], row['item_ref']
            self.assertEqual(self.library.widget_catalogue_details(*scope)['items'], [row])
            self.assertEqual(displayed, [101, 101])
            self.assertEqual(self.library.widget_catalogue_lists(*scope)['items'][0]['position'], 2)
            self.assertEqual(displayed, [101, 101])
            self.assertEqual(self.library.search_catalogue('Unique')['items'][0]['trakt_id'], 101)
            self.assertEqual(displayed, [101, 101, 101])

    def test_hidden_enrichment_conflicts_still_reject_the_whole_catalogue(self):
        duplicate = self.session.sources[2][0]['movie']
        for movie in (self.session.sources[1][0]['movie'], duplicate):
            movie.update(overview='Overview', rating=8, votes=25, released='2022-02-01')
            movie['ids']['tmdb'] = 10
        shared, = self.view('catalogue_shared')['items']
        self.assertEqual((shared['tmdb_id'], shared['trakt_rating'], shared['trakt_votes'],
                          shared['overview'], shared['list_count']), (10, 8.0, 25, 'Overview', 2))
        for change in [{'ids': {'trakt': 1, 'tmdb': 11}}, {'overview': 'Different'}, {'rating': 9},
                       {'votes': 26}, {'released': '2022-02-02'}]:
            with self.subTest(change=change), patch.dict(duplicate, change):
                with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
                    self.view('catalogue_shows')
                with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
                    self.library.search_catalogue('Straße')

    def test_visible_page_only_issues_title_and_source_locators(self):
        self.session.sources = {1: [title(i) for i in range(1, 22)], 2: [title(22)]}
        feed = 'catalogue_all'
        with patch.object(self.store, 'widget_feed_item_refs', wraps=self.store.widget_feed_item_refs) as issue, \
             patch.object(self.store, 'widget_item_refs', wraps=self.store.widget_item_refs) as bind:
            result = self.library.widget_catalogue_page(feed, self.refs[feed], 2)
            self.assertEqual(result['total_items'], 22)
            self.assertEqual(issue.call_args.args[2], [('movie', 21), ('movie', 22)])
            self.assertEqual([c.args[2] for c in bind.call_args_list], [[('movie', 21)], [('movie', 22)]])
        with self.assertRaisesRegex(ApiError, 'page_unavailable'):
            self.library.widget_catalogue_page(feed, self.refs[feed], 3)

    def test_inconsistent_duplicate_or_partial_source_invalidates_even_hidden_rows(self):
        self.session.sources[1].append(title(1))
        with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
            self.view('catalogue_shows')
        self.session.sources[1].pop()
        self.session.sources[2][0] = title(1, 'Conflict')
        with self.assertRaisesRegex(ApiError, 'conflicting_metadata'):
            self.library.search_catalogue('Straße')
        def fail(operation):
            if operation == 'list_items' and self.session.calls.count(operation) == 2:
                raise ApiError('invalid_pagination')
        self.session.calls.clear()
        self.session.hook = fail
        with self.assertRaisesRegex(ApiError, 'invalid_pagination'):
            self.view()

    def test_empty_search_rechecks_selection_after_building_the_result(self):
        self.choose()
        page_result = self.library._page_result

        def change_selection(*args):
            result = page_result(*args)
            self.choose(1)
            return result

        with patch.object(self.library, '_page_result', change_selection):
            with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
                self.library.search_catalogue('Series')
        self.assertEqual(self.session.calls, ['settings'])

    def test_selection_and_account_changes_during_and_after_reads(self):
        for stage in ('lists', 'list_items'):
            self.choose(1, 2)
            self.session.hook = lambda op: self.choose(2) if op == stage else None
            with self.assertRaises(PreferencesError):
                self.view()
        self.session.hook = lambda op: None
        result = self.view()
        self.session.generation += 1
        self.session.account = 'other'
        with self.assertRaises(AuthError):
            result['guard']()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.view()

    def test_invalid_feed_and_reference_domains(self):
        for feed in ('next', 'dashboard_all', None, [], False):
            with self.assertRaisesRegex(ApiError, 'invalid_feed'):
                self.library.widget_catalogue(feed, self.refs['catalogue_all'])
        for bad in (None, 'invalid', True):
            with self.assertRaisesRegex(ApiError, 'invalid_widget_reference'):
                self.library.widget_catalogue('catalogue_all', bad)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue('catalogue_all', self.refs['catalogue_movies'])
        self.assertEqual(self.session.calls, ['settings'])
        shared = self.view('catalogue_shared')['items'][0]
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_catalogue_details('catalogue_all', self.refs['catalogue_all'], shared['item_ref'])

    def test_limit_counts_distinct_titles_before_filtering(self):
        self.session.sources = {1: [title(i) for i in range(1, 10001)], 2: [title(1)], 3: [], 4: [], 5: [], 6: []}
        self.choose(1, 2, 3, 4, 5)
        page = self.library.widget_catalogue_page('catalogue_all', self.refs['catalogue_all'], 500)
        self.assertEqual((page['total_items'], len(page['items'])), (10000, 20))
        self.session.sources[2].append(title(1, kind='show'))
        with self.assertRaisesRegex(ApiError, 'catalogue_limit'):
            self.view('catalogue_shared')
        self.choose(1, 2, 3, 4, 5, 6)
        self.session.calls.clear()
        with self.assertRaisesRegex(ApiError, 'catalogue_limit'):
            self.library.search_catalogue('Series')
        self.assertNotIn('list_items', self.session.calls)
