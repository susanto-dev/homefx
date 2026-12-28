"""Selected-title discovery uses synthetic responses and opaque scoped locators."""
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib import trakt_library
from resources.lib.trakt_auth import AuthError, TokenSet
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_preferences import PreferencesError


class TitleDiscoveryTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.results = [{'ids': {'trakt': 32}, 'title': 'Z result'},
                        {'ids': {'trakt': 31}, 'title': 'A result', 'year': 2026}]
        self.intercept = self.response

    def response(self, path):
        if path.startswith('/search/'):
            kind = urlsplit(path).path.rsplit('/', 1)[1]
            return Response(200, body=[{'type': kind, kind: row} for row in self.results])
        if '/related?' in path:
            return Response(200, body=self.results)
        return None

    def source_refs(self, kind='movie'):
        ref = self.library.widget_sources()['items'][0]['ref']
        row = next(row for row in self.library.widget_list(ref)['items'] if row['kind'] == kind)
        return ref, row['item_ref']

    def test_search_and_related_preserve_relevance_without_watch_or_playability_claims(self):
        for kind, mode in [('movie', 'search'), ('show', 'search'), ('movie', 'related')]:
            with self.subTest(kind=kind, mode=mode):
                ref, item = self.source_refs(kind)
                rows = self.library.widget_discovery(ref, item, mode)['items']
                self.assertEqual([row['trakt_id'] for row in rows], [32, 31])
                self.assertTrue(all(row['kind'] == kind and row['watched'] is None
                                    and row['release_status'] == 'unknown' and not row['playable']
                                    and 'release_at' not in row for row in rows))
                self.assertTrue(all(len(row['result_ref']) == 64 and 'item_ref' not in row for row in rows))
        self.assertFalse(any('/sync/' in path or '/history' in path for path in self.calls))

    def test_uncached_discovery_details_resolve_the_source_folder_once(self):
        ref, item = self.source_refs()
        for mode in ('search', 'related'):
            with self.subTest(mode=mode):
                row = self.library.widget_discovery(ref, item, mode)['items'][0]
                self.library = self.reopen()
                self.library._cache = trakt_library.MemoryCache(ttl=0)
                self.calls.clear()
                detail = self.library.widget_discovery_details(ref, item, mode, row['result_ref'])
                self.assertEqual(detail['items'], [row])
                self.assertEqual(self.calls.count("/users/settings"), 1)
                self.assertEqual(sum(path.startswith('/users/me/lists?') for path in self.calls), 1)
                self.assertEqual(sum(path.startswith('/users/likes/lists?') for path in self.calls), 1)
                self.assertEqual(sum('/items?' in path for path in self.calls), 1)

    def test_switch_before_discovery_never_sends_previous_title_to_replacement_account(self):
        ref, item = self.source_refs()
        for mode, name in (('search', 'search_arguments'), ('related', 'metadata_id')):
            with self.subTest(mode=mode):
                self.store.install(TokenSet('synthetic-a', 'synthetic-refresh', 10000))
                self.library = self.reopen()
                self.library.widget_list(ref)
                self.calls.clear()
                validate = getattr(trakt_library, name)

                def switch(*args, original=validate):
                    result = original(*args)
                    self.store.install(TokenSet('synthetic-b', 'synthetic-refresh', 10000))
                    return result

                with patch.object(trakt_library, name, side_effect=switch):
                    with self.assertRaisesRegex(AuthError, 'session_changed'):
                        self.library.widget_discovery(ref, item, mode)
                self.assertEqual(self.calls, [])
                self.assertIsNone(self.library._generation)

    def test_search_uses_current_title_as_literal_and_does_not_persist_query(self):
        title = 'café + [synthetic]:?'
        self.items[0]['movie']['title'] = title
        ref, item = self.source_refs()
        self.library.widget_discovery(ref, item, 'search')
        path = next(path for path in self.calls if path.startswith('/search/'))
        self.assertEqual(parse_qs(urlsplit(path).query)['query'], [r'café \+ \[synthetic\]\:\?'])
        for file in Path(self.profile).rglob('*'):
            if file.is_file():
                self.assertNotIn(title.encode(), file.read_bytes())

    def test_invalid_routes_fail_before_account_reads(self):
        for ref, item, mode in [('x', 'a' * 64, 'search'), ('a' * 64, 'x', 'search'),
                                ('a' * 64, 'b' * 64, 'Search'), ('a' * 64, 'b' * 64, None)]:
            with self.subTest(mode=mode), self.assertRaises(ApiError):
                self.library.widget_discovery(ref, item, mode)
        with self.assertRaises(ApiError):
            self.library.widget_discovery_details('a' * 64, 'b' * 64, 'search', 'bad')
        self.assertEqual(self.calls, [])

    def test_show_related_and_long_title_never_make_discovery_request(self):
        ref, item = self.source_refs('show')
        with self.assertRaisesRegex(ApiError, 'invalid_discovery'):
            self.library.widget_discovery(ref, item, 'related')
        self.items[0]['movie']['title'] = 'x' * 129
        self.library = self.reopen()
        ref, item = self.source_refs()
        with self.assertRaisesRegex(ApiError, 'invalid_search'):
            self.library.widget_discovery(ref, item, 'search')
        self.assertFalse(any('/search/' in path or '/related?' in path for path in self.calls))

    def test_detail_revalidates_results_and_selected_source_on_new_invocation(self):
        ref, item = self.source_refs()
        row = self.library.widget_discovery(ref, item, 'search')['items'][0]
        self.library = self.reopen()
        self.assertEqual(self.library.widget_discovery_details(ref, item, 'search', row['result_ref'])['items'], [row])
        self.results.pop(0)
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_details(ref, item, 'search', row['result_ref'])
        self.items = self.items[1:]
        self.library = self.reopen()
        self.calls.clear()
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery(ref, item, 'search')
        self.assertFalse(any('/search/' in path for path in self.calls))

    def test_detail_rejects_cross_mode_and_arbitrary_result(self):
        ref, item = self.source_refs()
        result = self.library.widget_discovery(ref, item, 'search')['items'][0]['result_ref']
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_details(ref, item, 'related', result)
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.library.widget_discovery_details(ref, item, 'search', 'a' * 64)

    def test_empty_success_is_distinct_from_unavailable_service(self):
        ref, item = self.source_refs()
        self.results = []
        self.assertEqual(self.library.widget_discovery(ref, item, 'search')['items'], [])
        self.library = self.reopen()
        self.intercept = lambda path: Response(503, body={}) if path.startswith('/search/') else None
        with self.assertRaises(ApiError):
            self.library.widget_discovery(ref, item, 'search')

    def test_account_deselection_and_clear_during_request_discard_results(self):
        for mutation in ('account', 'deselect', 'clear'):
            with self.subTest(mutation=mutation):
                self.setUp()
                ref, item = self.source_refs()
                def changed(path, mutation=mutation):
                    if path.startswith('/search/'):
                        if mutation == 'account':
                            self.store.install(TokenSet('synthetic-b', 'synthetic-refresh', 10000))
                        elif mutation == 'deselect':
                            self.preferences.save('synthetic-a', [])
                        else:
                            self.preferences.clear_all()
                    return self.response(path)
                self.intercept = changed
                with self.assertRaises((AuthError, ApiError)):
                    self.library.widget_discovery(ref, item, 'search')
                self.assertIsNone(self.library._generation)

    def test_revision_change_during_discovery_request_discards_rows(self):
        revision = [0]
        with patch.object(self.library, '_data_revision', side_effect=lambda: revision[0]):
            ref, item = self.source_refs()
            def changed(path):
                if path.startswith('/search/'):
                    revision[0] += 1
                return self.response(path)
            self.intercept = changed
            with self.assertRaisesRegex(ApiError, 'data_changed'):
                self.library.widget_discovery(ref, item, 'search')
            self.assertIsNone(self.library._generation)

    def test_revision_change_and_late_final_guard_discard_results(self):
        revision = [0]
        with patch.object(self.library, '_data_revision', side_effect=lambda: revision[0]):
            ref, item = self.source_refs()
            result = self.library.widget_discovery(ref, item, 'search')
            revision[0] += 1
            with self.assertRaisesRegex(ApiError, 'data_changed'):
                result['guard']()
        self.library = self.reopen()
        ref, item = self.source_refs()
        result = self.library.widget_discovery(ref, item, 'related')
        self.preferences.save('synthetic-a', [])
        with self.assertRaises((AuthError, ApiError)):
            result['guard']()

    def test_discovery_reference_domains_and_epoch_binding(self):
        account, key = 'synthetic-a', 'trakt-list:1'
        self.preferences.save(account, [key, 'trakt-list:2'])
        self.preferences.save('synthetic-b', [key])
        epoch = self.preferences.snapshot(account)[0]
        def reference(account=account, key=key, source=('movie', 10), mode='search', target=('movie', 32)):
            return self.preferences.widget_discovery_refs(account, key, source, mode, [target], epoch)[0]
        baseline = reference()
        variants = [reference(account='synthetic-b'), reference(key='trakt-list:2'),
                    reference(source=('movie', 11)), reference(mode='related'),
                    reference(source=('show', 10), target=('show', 32)), reference(target=('movie', 33)),
                    self.preferences.widget_item_refs(account, key, [('movie', 32)], epoch)[0]]
        self.assertEqual(len(set([baseline] + variants)), len(variants) + 1)
        self.assertEqual(reference(), baseline)
        self.preferences.save(account, [])
        with self.assertRaises(PreferencesError):
            reference()
        self.preferences.save(account, [key])
        self.preferences.clear_all()
        self.preferences.save(account, [key])
        with self.assertRaises(PreferencesError):
            reference()

    def test_discovery_reference_rejects_malformed_identities(self):
        epoch = self.preferences.snapshot('synthetic-a')[0]
        for source, mode, identities in [(('movie', True), 'search', []),
                (('show', 20), 'related', []), (('movie', 10), 'bogus', []),
                (('movie', 10), 'search', [('show', 1)]),
                (('movie', 10), 'search', [('movie', 1), ('movie', 1)]),
                (('movie', 10), 'search', [('movie', 2 ** 63)]),
                (('movie', 10), 'search', [('movie', 1)] * 10001)]:
            with self.subTest(source=source, mode=mode), self.assertRaises(PreferencesError):
                self.preferences.widget_discovery_refs('synthetic-a', 'trakt-list:1', source, mode, identities, epoch)


if __name__ == '__main__':
    unittest.main()
