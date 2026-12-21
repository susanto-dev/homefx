"""Selected title catalogue with an offline session and temporary preferences."""
import tempfile
import unittest
from unittest.mock import patch

from test_combined_movies import Session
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
                                           'catalogue_shared'])
        self.assertEqual(len(set(self.refs.values())), 4)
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
